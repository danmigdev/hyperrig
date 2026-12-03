/* The allocator grows by 4096-byte pages. Reserve both 1024-byte IIS
 * lanes above its last reachable page and below the boot/recovery bytes. */
ultrarig_heap_end = 0x01c7f200;
hyperrig_mini_iis_dma_start = ultrarig_heap_end;
hyperrig_mini_iis_dma_end = hyperrig_mini_iis_dma_start + 2048;
ASSERT((hyperrig_mini_iis_dma_start & 31) == 0, "IIS DMA alignment")
ASSERT(hyperrig_mini_iis_dma_end <= 0x01c7fb8c, "IIS DMA overlaps recovery records")
