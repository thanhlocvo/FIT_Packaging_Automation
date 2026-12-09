"""
Step "svn_commit": commit the new FITModules_MP folder to SVN.
Dry run unless --commit is given.

Placeholder until refactor step 16.
"""


def run(ctx) -> None:
    mode = "COMMIT" if ctx.options.commit else "dry run (no --commit)"
    print(f"  [PLACEHOLDER] svn_commit, {mode}: implemented in refactor step 16")
