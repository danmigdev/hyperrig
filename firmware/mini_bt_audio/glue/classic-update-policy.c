/* The pinned SDK deletes stale Classic keys on its documented failure paths.
 * The application does not register a Classic Bluetooth update transport. */
const int config_delete_link_key = 1;
const int config_update_mode = 0;
void (*lmp_ch_update_resume_hdl)(void *);
