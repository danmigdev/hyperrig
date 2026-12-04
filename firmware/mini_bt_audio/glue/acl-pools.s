/* ACL pool sizes from AC79 SDK V1.2.13 demo_edr/include/app_config.h.
 * The product memory layout and DMA placement still require validation. */
.section .bss.acl_pools,"aw",@nobits
.p2align 2
.global acl_tx_pool
.global acl_tx_pool_end
.global acl_rx_pool
.global acl_rx_pool_end
acl_tx_pool:
.space 8192
acl_tx_pool_end:
acl_rx_pool:
.space 12288
acl_rx_pool_end:
