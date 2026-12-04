/* The UltraRig application image, in app.bin order: the flash text, the RAM image (run at 0x01c00000,
 * stored after the flash text) and the trailing table. Every bound follows the sizes of the sections, so the code
 * may grow; the unchanged source gives the original addresses. The MINI image builder links mini/append.ld after
 * this script, with the code it appends; the RAM data and the zeroed data of that code (mini/c) join the RAM image
 * and the bss here. The G target has none. */
SECTIONS {
  .flash 0x02000120 : { flash.o(.flash) }
  ultrarig_flash_text_end = .;
  .ram 0x01c00000 : AT(0x05000000) {
    ram.o(.ram)
    audio/*.o(.ram_text .ram_text.*) guard/*.o(.ram_text .ram_text.*) c/*.o(.ram_text .ram_text.*)

    . = ALIGN(2);
    KEEP(bt-runtime.o(.text))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_hci_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.bt_rf_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.hci_controller_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_db_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_sm_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_att_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_ll_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.lmp_irq_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.link_bulk_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.link_task_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.uECC_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_gatt_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.hmac_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.wlc_init))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.wlc_main))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.ensure_output_hook))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_audio_avdtp_receiver_start))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.rodata))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.str1.1))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_stack_const))
    . = ALIGN(16);
    KEEP(bt-runtime.o(.rodata.str1.16))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.rodata.cst32))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.uECC_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_sm_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.classic_rf_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.hci_controller_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_ll_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_rf_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_rf_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.rodata.prio_init_table))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.rodata.weight_init_table))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.rodata.cca_busy_en_table))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_0))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_1))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_2))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_3))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_4))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_5))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_6))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_7))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.prio_init_))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_0))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_1))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_2))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_3))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_4))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_5))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_6))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_7))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.rodata.weight_init_))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.rodata.ensure_output_hook.binding))
    . = ALIGN(1);
    KEEP(01-audio_handoff.o(.rodata.str1.1))
    ultrarig_ram_code_end = .;
    audio/*.o(.data .data.* .sdata .sdata.*) guard/*.o(.data .data.* .sdata .sdata.*) c/*.o(.data .data.* .sdata .sdata.*)
    . = ALIGN(4);
    __hr_sdk_005_034_start = .;
    KEEP(sdk/object005.o(.data.OI_Codec_Copyright))
    __hr_sdk_005_034_end = .;
    . = ALIGN(4);
    __hr_sdk_010_074_start = .;
    KEEP(sdk/object010.o(.data.codecVersion))
    __hr_sdk_010_074_end = .;

    . = ALIGN(4);
    KEEP(bt-runtime.o(.data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_stack_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_rf_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.classic_lmp_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.classic_rf_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.hci_controller_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_ll_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_hci_data))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_rf_data))
  }
  ultrarig_ram_image_load = LOADADDR(.ram);
  ultrarig_ram_image_size = SIZEOF(.ram);
  /* The bss follows the RAM image and keeps the original start modulo 32 (0x01c2030c), and with it the
   * alignment of what it holds. The heap starts at its end aligned to 32 and ends at the fixed 0x01c7fba0. */
  ultrarig_bss_start = ADDR(.ram) + SIZEOF(.ram) + ((0x0c - (ADDR(.ram) + SIZEOF(.ram))) & 31);
  .bss ultrarig_bss_start (NOLOAD) : {
    KEEP(c/air.o(.bss))
    KEEP(c/scenes.o(.bss))
    KEEP(c/scene_memory.o(.bss.hyperrig_scenes))
    KEEP(c/usb_host_midi.o(.bss))
    KEEP(c/ramp.o(.bss))
    ram.o(.bss)
    audio/*.o(.bss .bss.* .sbss .sbss.* COMMON) guard/*.o(.bss .bss.* .sbss .sbss.* COMMON) c/*.o(.bss .bss.* .sbss .sbss.* COMMON)
    . = ALIGN(4);
    __hr_sdk_019_123_start = .;
    __hr_sdk_019_123_end = .;
    . = ALIGN(4);
    __hr_sdk_019_124_start = .;
    __hr_sdk_019_124_end = .;
    . = ALIGN(4);
    __hr_sdk_019_125_start = .;
    __hr_sdk_019_125_end = .;
    . = ALIGN(4);
    __hr_sdk_019_126_start = .;
    __hr_sdk_019_126_end = .;
    . = ALIGN(4);
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_stack_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_gatt_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_att_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_sm_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.classic_lmp_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.classic_rf_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.hci_controller_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_ll_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_hci_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_rf_bss))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.ble_db_bss))
    . = ALIGN(16);
    KEEP(bt-runtime.o(.bss))
    . = ALIGN(4);
    KEEP(ram.o(.bss.bredr_exchange))
    KEEP(bt-runtime.o(.bss.acl_pools))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bss..L_MergedGlobals))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bss.active_connection))
    . = ALIGN(4);
    KEEP(00-audio_owner.o(.bss.registered_owner))
    . = ALIGN(4);
    KEEP(00-audio_owner.o(.bss.output_ready))
  }
  ultrarig_bss_size = SIZEOF(.bss);
  ultrarig_heap_start = ALIGN(ADDR(.bss) + SIZEOF(.bss), 32);
  .tail ALIGN(ultrarig_flash_text_end, 4) : AT(ALIGN(ultrarig_flash_text_end, 4)) { tail.o(.tail) }
  ultrarig_app_end = LOADADDR(.tail) + SIZEOF(.tail);
}
/* The end of the heap: fixed, below the boot area at the top of the RAM (the allocator holds it as a number). */
ultrarig_heap_end = 0x01c7f200;
hyperrig_mini_iis_dma_start = ultrarig_heap_end;
hyperrig_mini_iis_dma_end = hyperrig_mini_iis_dma_start + 2048;
ASSERT((hyperrig_mini_iis_dma_start & 31) == 0, "IIS DMA alignment")
ASSERT(hyperrig_mini_iis_dma_end <= 0x01c7fb8c, "IIS DMA overlaps recovery records")
ASSERT(ultrarig_heap_start < ultrarig_heap_end, "the bss reaches the end of the heap")
/* A call to an undefined weak function, which the original link resolved to 0. */
ultrarig_absolute_00000000 = 0x0;
/* The entries and the end of the code the MINI image appends after app.bin, called by the MINI changes: their MINI
 * v4 addresses, unless the link holds that code (tools/build_hyperrig_mini_image.py with mini/append.ld). These
 * defaults let the MINI target build alone, as tools/build_ultrarig_app.py --target mini does. */
PROVIDE(hyperrig_mini_g_audio_pre_current_clock = 0x02076aac);
PROVIDE(hyperrig_mini_g_audio_post = 0x02076cd6);
PROVIDE(hyperrig_mini_entry_guard_v2 = 0x020773c8);
PROVIDE(hyperrig_mini_append_end = 0x020774f4);

k = L02035124;
hyperrig_att_table = hr_bt_app_att_table;

/* shared MINI CRC16 table */
crc16_table = ADDR(.flash) + 0x48ee8;

hr_bredr_resident_unchanged = (ABSOLUTE(L01c21370) == ultrarig_bss_start + 4196);
hr_bredr_pool_starts_after_table = (ABSOLUTE(acl_tx_pool) >= ABSOLUTE(L01c2030c) + 4196);
hr_bredr_pool_ends_in_window = (ABSOLUTE(acl_rx_pool_end) - ABSOLUTE(L01c2030c) <= 65535);
ASSERT(hr_bredr_resident_unchanged, "resident BSS offset changed");
ASSERT(hr_bredr_pool_starts_after_table && hr_bredr_pool_ends_in_window, "BR/EDR ACL outside DMA window");
