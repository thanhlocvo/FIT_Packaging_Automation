"""
Step "svn_commit": put the new FITModules_MP folder into SVN
(Refactor_Proposal.md §5.2). Runs only with --commit. `--only svn_commit`
without --commit is a dry run: steps 1-3 only (the plan), nothing written.

Target: <target_mp_parent>/<new MP folder name>

 1. check out source_mp at the revision fetch used (read only), into
    <workspace>/svn_commit/wc
 2. make the working copy equal to the mp_update build, then svn add / svn
    delete what is new / gone (local only)
 3. show the plan: the svn copy (if the target is another folder) and the
    svn status of the working copy
    -> without --commit: stop here, nothing is written to SVN
 4. --commit: ask to type "yes" (--yes skips the question)
 5. target is another folder: svn copy source_mp@rev -> target (a server-side
    copy, history kept), then svn switch the working copy to the target
    target is the source folder itself: stop if it changed in SVN after the
    revision fetch used (someone else committed meanwhile)
 6. svn commit, once. The new revision goes to run_report.json.

Nothing is written to SVN before the "yes".
"""

from fit_release.steps import fetch, mp_update
from fit_release.svn import SvnError, mirror_tree

STEP = "svn_commit"
ask = input   # replaceable in tests


class SvnCommitError(RuntimeError):
    """The commit was refused or cannot be done safely."""


def _messages(ctx, source: str, target_name: str) -> tuple[str, str]:
    m = ctx.config.module
    title = f"{m.name.upper()} v{m.version} ({m.release_date})"
    copy_msg = f"{title}: create {target_name} as a copy of {source}"
    commit_msg = f"{title}: FITModules_MP package update (fit_release)"
    return copy_msg, commit_msg


def _confirm(ctx, target_url: str) -> bool:
    if ctx.options.yes:
        print("  confirmed by --yes")
        return True
    try:
        answer = ask(f"  Commit to {target_url}? Type 'yes' to continue: ")
    except EOFError:
        answer = ""
    return answer.strip().lower() == "yes"


def run(ctx) -> None:
    cfg = ctx.config
    fetched = fetch.load_result(ctx)
    build = mp_update.mp_dir(ctx)
    if not build.is_dir():
        raise SvnCommitError(f"no mp_update build in {build}; run mp_update first")

    source_url = cfg.source_mp.svn_link.rstrip("/")
    source_rev = fetched.revisions["source_mp"]
    target_url = f"{cfg.target_mp_parent.rstrip('/')}/{build.name}"
    needs_copy = target_url != source_url
    copy_msg, commit_msg = _messages(ctx, f"{source_url}@{source_rev}", build.name)

    print(f"  source     {source_url}@{source_rev}")
    print(f"  target     {target_url}")
    if needs_copy and ctx.svn.exists(target_url):
        raise SvnCommitError(f"target already exists in SVN: {target_url}\n  It was created "
                             f"before (an earlier run?). Check it, and delete it or pick another "
                             f"target_mp_parent / release_date.")

    # 1-2. local working copy with the build in it
    wc = ctx.step_dir(STEP) / "wc"
    print(f"  checkout   {source_url}@{source_rev}")
    ctx.svn.checkout(source_url, wc, source_rev)
    copied, removed = mirror_tree(build, wc)
    added, deleted = ctx.svn.sync(wc)
    status = ctx.svn.status(wc)

    # 3. plan
    print("  plan:")
    if needs_copy:
        print(f"    svn copy {source_url}@{source_rev}")
        print(f"          -> {target_url}")
        print(f"       -m \"{copy_msg}\"")
    print(f"    svn commit -m \"{commit_msg}\"   ({len(status)} changes)")
    for entry in status:
        print(f"      {entry}")
    ctx.report.add("svn_commit", "target_url", target_url)
    ctx.report.add("svn_commit", "copy_from", f"{source_url}@{source_rev}" if needs_copy else None)
    ctx.report.add("svn_commit", "status", [str(e) for e in status])
    ctx.report.add("svn_commit", "files", {"copied": len(copied), "removed": len(removed),
                                           "svn_add": len(added), "svn_delete": len(deleted)})

    if not ctx.options.commit:
        print("  dry run (--only svn_commit without --commit): nothing written to SVN")
        ctx.report.add("svn_commit", "mode", "dry run")
        return
    ctx.report.add("svn_commit", "mode", "commit")

    if not status and not needs_copy:
        print("  nothing to commit: SVN already has this content")
        ctx.report.add("svn_commit", "commit_revision", None)
        return

    # 4. confirm
    if not _confirm(ctx, target_url):
        ctx.report.add("svn_commit", "commit_revision", None)
        raise SvnCommitError("commit cancelled (answer was not 'yes'); nothing written to SVN")

    # 5. target folder
    if needs_copy:
        copy_rev = ctx.svn.copy(source_url, source_rev, target_url, copy_msg)
        print(f"  copied     r{copy_rev}  {target_url}")
        ctx.report.add("svn_commit", "copy_revision", copy_rev)
        ctx.svn.switch(wc, target_url)
        if ctx.svn.url_of(wc).rstrip("/") != target_url:
            raise SvnCommitError(f"working copy {wc} did not switch to {target_url}")
    else:
        head = ctx.svn.last_changed_revision(source_url)
        if head != source_rev:
            raise SvnCommitError(
                f"{source_url} changed in SVN after this build fetched it "
                f"(r{source_rev} -> r{head}). Run the build again so it includes that change.")

    # 6. commit
    if not ctx.svn.status(wc):
        print("  nothing to commit after the copy: the content is the same")
        ctx.report.add("svn_commit", "commit_revision", None)
        return
    try:
        revision = ctx.svn.commit(wc, commit_msg)
    except SvnError as exc:
        raise SvnCommitError(
            f"svn commit failed: {exc}\n  Working copy: {wc} (kept with --workspace or --debug)"
            + (f"\n  Note: {target_url} was already created by the svn copy" if needs_copy else "")
        ) from None
    print(f"  committed  r{revision}  {target_url}")
    ctx.report.add("svn_commit", "commit_revision", revision)
