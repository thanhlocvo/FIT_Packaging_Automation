"""The release steps. Each module has run(ctx); see fit_release.runner for the order."""

from fit_release.steps import (
    apn_compare,
    fetch,
    fitmodules_apn,
    mp_update,
    svn_commit,
    zip_package,
)

STEPS = {
    "fetch": fetch.run,
    "apn_compare": apn_compare.run,
    "fitmodules_apn": fitmodules_apn.run,
    "zip_package": zip_package.run,
    "mp_update": mp_update.run,
    "svn_commit": svn_commit.run,
}
