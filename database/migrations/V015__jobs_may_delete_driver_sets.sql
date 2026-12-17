-- V015: role_jobs may delete plan.DriverSet rows.
-- The monthly roll-forward publishes the official version through jobs/rollforward.py::ensure_official_version, which clears the
-- driver set of the version before it writes it again (so a repeated run gives the same result). The job ran as db_owner in
-- every test so far; run as role_jobs (what the managed identity id-jobs is in Azure) it stopped with "The DELETE permission was
-- denied on the object 'DriverSet'" (test_rollforward_as_role.py, milestone 3.3). This is the only right the roll was missing.
-- An addition to the permission list in DATA_CONTRACT.md section 4, recorded in the change log; no other role changes.

GRANT DELETE ON [plan].[DriverSet] TO [role_jobs];
GO
