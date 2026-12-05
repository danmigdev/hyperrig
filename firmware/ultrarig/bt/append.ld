/* The code the HyperRig MINI image appends after app.bin, placed by the same link as the application:
 * tools/build_hyperrig_mini_image.py links with app.ld, then with this script. The code runs in place from flash,
 * after the application's trailing table, word aligned:
 * - the audio shim v2 (mini/shims): its code, then its constants, word aligned;
 * - the any-one-footswitch entry guard (mini/shims), word aligned;
 * - the code and the constants of the files in mini/c, word aligned.
 * The data and the zeroed data of mini/c go into the RAM image and the bss (app.ld).
 * The object paths are relative to the link directory: audio/, guard/ and c/. In the original MINI v4 build the
 * shim and the guard were two links of their own (audio_port.ld and append.ld in firmware/mini); this script
 * gives the same bytes at the same addresses. */
SECTIONS {
  .append ALIGN(ultrarig_app_end, 4) : AT(ALIGN(ultrarig_app_end, 4)) {
    hyperrig_mini_audio_start = .;
    audio/*.o(.text .text.*)
    . = ALIGN(4);
    audio/*.o(.rodata .rodata.* .data.rel.ro .data.rel.ro.*)
    hyperrig_mini_audio_end = .;
    . = ALIGN(4);
    hyperrig_mini_guard_start = .;
    KEEP(guard/*.o(.text.hyperrig_mini_entry_guard_v2))
    guard/*.o(.text.hyperrig_mini_entry_recovery_check)
    guard/*.o(.text.hyperrig_mini_entry_recovery_to_rom)
    hyperrig_mini_guard_end = .;
    . = ALIGN(4);
    hyperrig_mini_c_start = .;
    c/*.o(.text .text.* .rodata .rodata.* .data.rel.ro .data.rel.ro.*)
    . = ALIGN(2);
    __hr_sdk_000_000_start = .;
    KEEP(sdk/object000.o(.text.OI_CODEC_SBC_Alloc))
    __hr_sdk_000_000_end = .;
    . = ALIGN(2);
    __hr_sdk_001_001_start = .;
    KEEP(sdk/object001.o(.text.OI_SBC_ComputeBitAllocation))
    __hr_sdk_001_001_end = .;
    . = ALIGN(2);
    __hr_sdk_001_002_start = .;
    KEEP(sdk/object001.o(.text.OI_CODEC_SBC_CalculateBitrate))
    __hr_sdk_001_002_end = .;
    . = ALIGN(2);
    __hr_sdk_001_003_start = .;
    KEEP(sdk/object001.o(.text.OI_CODEC_SBC_CalculateBitpool))
    __hr_sdk_001_003_end = .;
    . = ALIGN(2);
    __hr_sdk_001_004_start = .;
    KEEP(sdk/object001.o(.text.OI_CODEC_SBC_CalculatePcmBytes))
    __hr_sdk_001_004_end = .;
    . = ALIGN(2);
    __hr_sdk_001_005_start = .;
    KEEP(sdk/object001.o(.text.OI_CODEC_SBC_CalculateFramelen))
    __hr_sdk_001_005_end = .;
    . = ALIGN(2);
    __hr_sdk_001_006_start = .;
    KEEP(sdk/object001.o(.text.dualBitAllocation))
    __hr_sdk_001_006_end = .;
    . = ALIGN(2);
    __hr_sdk_001_007_start = .;
    KEEP(sdk/object001.o(.text.stereoBitAllocation))
    __hr_sdk_001_007_end = .;
    . = ALIGN(2);
    __hr_sdk_002_009_start = .;
    KEEP(sdk/object002.o(.text.OI_SBC_MaxBitpool))
    __hr_sdk_002_009_end = .;
    . = ALIGN(2);
    __hr_sdk_002_010_start = .;
    KEEP(sdk/object002.o(.text.internal_CalculateFramelen))
    __hr_sdk_002_010_end = .;
    . = ALIGN(2);
    __hr_sdk_002_011_start = .;
    KEEP(sdk/object002.o(.text.internal_CalculateBitrate))
    __hr_sdk_002_011_end = .;
    . = ALIGN(2);
    __hr_sdk_002_012_start = .;
    KEEP(sdk/object002.o(.text.OI_SBC_CalculateFrameAndHeaderlen))
    __hr_sdk_002_012_end = .;
    . = ALIGN(2);
    __hr_sdk_002_013_start = .;
    KEEP(sdk/object002.o(.text.computeBitneed))
    __hr_sdk_002_013_end = .;
    . = ALIGN(2);
    __hr_sdk_002_014_start = .;
    KEEP(sdk/object002.o(.text.adjustToFitBitpool))
    __hr_sdk_002_014_end = .;
    . = ALIGN(2);
    __hr_sdk_002_015_start = .;
    KEEP(sdk/object002.o(.text.allocAdjustedBits))
    __hr_sdk_002_015_end = .;
    . = ALIGN(2);
    __hr_sdk_002_016_start = .;
    KEEP(sdk/object002.o(.text.allocExcessBits))
    __hr_sdk_002_016_end = .;
    . = ALIGN(2);
    __hr_sdk_002_017_start = .;
    KEEP(sdk/object002.o(.text.oneChannelBitAllocation))
    __hr_sdk_002_017_end = .;
    . = ALIGN(2);
    __hr_sdk_002_018_start = .;
    KEEP(sdk/object002.o(.text.monoBitAllocation))
    __hr_sdk_002_018_end = .;
    . = ALIGN(2);
    __hr_sdk_003_021_start = .;
    KEEP(sdk/object003.o(.text.OI_BITSTREAM_ReadInit))
    __hr_sdk_003_021_end = .;
    . = ALIGN(2);
    __hr_sdk_003_022_start = .;
    KEEP(sdk/object003.o(.text.OI_BITSTREAM_ReadUINT))
    __hr_sdk_003_022_end = .;
    . = ALIGN(2);
    __hr_sdk_003_023_start = .;
    KEEP(sdk/object003.o(.text.OI_BITSTREAM_ReadUINT4Aligned))
    __hr_sdk_003_023_end = .;
    . = ALIGN(2);
    __hr_sdk_003_024_start = .;
    KEEP(sdk/object003.o(.text.OI_BITSTREAM_ReadUINT8Aligned))
    __hr_sdk_003_024_end = .;
    . = ALIGN(2);
    __hr_sdk_004_025_start = .;
    KEEP(sdk/object004.o(.text.OI_CODEC_SBC_DecoderConfigureRaw))
    __hr_sdk_004_025_end = .;
    . = ALIGN(2);
    __hr_sdk_004_026_start = .;
    KEEP(sdk/object004.o(.text.OI_CODEC_SBC_DecodeRaw))
    __hr_sdk_004_026_end = .;
    . = ALIGN(2);
    __hr_sdk_004_027_start = .;
    KEEP(sdk/object004.o(.text.OI_CODEC_SBC_DecoderLimit))
    __hr_sdk_004_027_end = .;
    . = ALIGN(2);
    __hr_sdk_005_028_start = .;
    KEEP(sdk/object005.o(.text.internal_DecoderReset))
    __hr_sdk_005_028_end = .;
    . = ALIGN(2);
    __hr_sdk_005_029_start = .;
    KEEP(sdk/object005.o(.text.OI_SBC_ReadHeader_mSBC))
    __hr_sdk_005_029_end = .;
    . = ALIGN(2);
    __hr_sdk_005_030_start = .;
    KEEP(sdk/object005.o(.text.OI_SBC_ReadHeader))
    __hr_sdk_005_030_end = .;
    . = ALIGN(2);
    __hr_sdk_005_031_start = .;
    KEEP(sdk/object005.o(.text.OI_SBC_ReadScalefactors))
    __hr_sdk_005_031_end = .;
    . = ALIGN(2);
    __hr_sdk_005_032_start = .;
    KEEP(sdk/object005.o(.text.OI_SBC_ReadSamples))
    __hr_sdk_005_032_end = .;
    . = ALIGN(2);
    __hr_sdk_006_038_start = .;
    KEEP(sdk/object006.o(.text.FindSyncword))
    __hr_sdk_006_038_end = .;
    . = ALIGN(2);
    __hr_sdk_006_039_start = .;
    KEEP(sdk/object006.o(.text.DecodeBody))
    __hr_sdk_006_039_end = .;
    . = ALIGN(2);
    __hr_sdk_006_040_start = .;
    KEEP(sdk/object006.o(.text.internal_DecodeRaw))
    __hr_sdk_006_040_end = .;
    . = ALIGN(2);
    __hr_sdk_006_041_start = .;
    KEEP(sdk/object006.o(.text.OI_CODEC_SBC_DecoderReset))
    __hr_sdk_006_041_end = .;
    . = ALIGN(2);
    __hr_sdk_006_042_start = .;
    KEEP(sdk/object006.o(.text.OI_CODEC_mSBC_DecoderReset))
    __hr_sdk_006_042_end = .;
    . = ALIGN(2);
    __hr_sdk_006_043_start = .;
    KEEP(sdk/object006.o(.text.OI_CODEC_SBC_DecodeFrame))
    __hr_sdk_006_043_end = .;
    . = ALIGN(2);
    __hr_sdk_006_044_start = .;
    KEEP(sdk/object006.o(.text.OI_CODEC_SBC_SkipFrame))
    __hr_sdk_006_044_end = .;
    . = ALIGN(2);
    __hr_sdk_006_045_start = .;
    KEEP(sdk/object006.o(.text.OI_CODEC_SBC_FrameCount))
    __hr_sdk_006_045_end = .;
    . = ALIGN(2);
    __hr_sdk_006_046_start = .;
    KEEP(sdk/object006.o(.text.OI_SBC_ReadSamplesJoint4))
    __hr_sdk_006_046_end = .;
    . = ALIGN(2);
    __hr_sdk_006_047_start = .;
    KEEP(sdk/object006.o(.text.OI_SBC_ReadSamplesJoint8))
    __hr_sdk_006_047_end = .;
    . = ALIGN(2);
    __hr_sdk_006_048_start = .;
    KEEP(sdk/object006.o(.text.OI_SBC_ReadSamplesJoint))
    __hr_sdk_006_048_end = .;
    . = ALIGN(2);
    __hr_sdk_007_052_start = .;
    KEEP(sdk/object007.o(.text.OI_SBC_Dequant))
    __hr_sdk_007_052_end = .;
    . = ALIGN(2);
    __hr_sdk_007_053_start = .;
    KEEP(sdk/object007.o(.text.OI_SBC_Dequant_Unscaled))
    __hr_sdk_007_053_end = .;
    . = ALIGN(2);
    __hr_sdk_009_060_start = .;
    KEEP(sdk/object009.o(.text.crc_iterate_top4))
    __hr_sdk_009_060_end = .;
    . = ALIGN(2);
    __hr_sdk_009_061_start = .;
    KEEP(sdk/object009.o(.text.crc_iterate))
    __hr_sdk_009_061_end = .;
    . = ALIGN(2);
    __hr_sdk_009_062_start = .;
    KEEP(sdk/object009.o(.text.OI_SBC_CalculateChecksum_mSBC))
    __hr_sdk_009_062_end = .;
    . = ALIGN(2);
    __hr_sdk_009_063_start = .;
    KEEP(sdk/object009.o(.text.OI_SBC_CalculateChecksum))
    __hr_sdk_009_063_end = .;
    . = ALIGN(2);
    __hr_sdk_009_064_start = .;
    KEEP(sdk/object009.o(.text.OI_SBC_ExpandFrameFields))
    __hr_sdk_009_064_end = .;
    . = ALIGN(2);
    __hr_sdk_009_065_start = .;
    KEEP(sdk/object009.o(.text.shift_buffer))
    __hr_sdk_009_065_end = .;
    . = ALIGN(2);
    __hr_sdk_010_072_start = .;
    KEEP(sdk/object010.o(.text.OI_CODEC_Version))
    __hr_sdk_010_072_end = .;
    . = ALIGN(2);
    __hr_sdk_011_075_start = .;
    KEEP(sdk/object011.o(.text.SynthWindow80_generated))
    __hr_sdk_011_075_end = .;
    . = ALIGN(2);
    __hr_sdk_012_076_start = .;
    KEEP(sdk/object012.o(.text.default_mul_32s_32s_hi))
    __hr_sdk_012_076_end = .;
    . = ALIGN(2);
    __hr_sdk_012_077_start = .;
    KEEP(sdk/object012.o(.text.dct2_8))
    __hr_sdk_012_077_end = .;
    . = ALIGN(2);
    __hr_sdk_013_078_start = .;
    KEEP(sdk/object013.o(.text.default_mul_16s_32s_hi))
    __hr_sdk_013_078_end = .;
    . = ALIGN(2);
    __hr_sdk_013_079_start = .;
    KEEP(sdk/object013.o(.text.OI_SBC_SynthFrame_80))
    __hr_sdk_013_079_end = .;
    . = ALIGN(2);
    __hr_sdk_013_080_start = .;
    KEEP(sdk/object013.o(.text.cosineModulateSynth4))
    __hr_sdk_013_080_end = .;
    . = ALIGN(2);
    __hr_sdk_013_081_start = .;
    KEEP(sdk/object013.o(.text.SynthWindow40_int32_int32_symmetry_with_sum))
    __hr_sdk_013_081_end = .;
    . = ALIGN(2);
    __hr_sdk_013_082_start = .;
    KEEP(sdk/object013.o(.text.OI_SBC_SynthFrame_4SB))
    __hr_sdk_013_082_end = .;
    . = ALIGN(2);
    __hr_sdk_013_083_start = .;
    KEEP(sdk/object013.o(.text.OI_SBC_SynthFrame))
    __hr_sdk_013_083_end = .;
    . = ALIGN(2);
    __hr_sdk_014_087_start = .;
    KEEP(sdk/object014.o(.text.hr_sbc_frame_info))
    __hr_sdk_014_087_end = .;
    . = ALIGN(2);
    __hr_sdk_014_088_start = .;
    KEEP(sdk/object014.o(.text.reset_codec))
    __hr_sdk_014_088_end = .;
    . = ALIGN(2);
    __hr_sdk_014_089_start = .;
    KEEP(sdk/object014.o(.text.hr_sbc_init))
    __hr_sdk_014_089_end = .;
    . = ALIGN(2);
    __hr_sdk_014_090_start = .;
    KEEP(sdk/object014.o(.text.hr_sbc_discontinuity))
    __hr_sdk_014_090_end = .;
    . = ALIGN(2);
    __hr_sdk_014_091_start = .;
    KEEP(sdk/object014.o(.text.hr_sbc_decode))
    __hr_sdk_014_091_end = .;
    . = ALIGN(2);
    __hr_sdk_015_093_start = .;
    KEEP(sdk/object015.o(.text.memcpy))
    __hr_sdk_015_093_end = .;
    . = ALIGN(2);
    __hr_sdk_015_094_start = .;
    KEEP(sdk/object015.o(.text.memset))
    __hr_sdk_015_094_end = .;
    . = ALIGN(2);
    __hr_sdk_015_095_start = .;
    KEEP(sdk/object015.o(.text.memcmp))
    __hr_sdk_015_095_end = .;
    . = ALIGN(2);
    __hr_sdk_015_096_start = .;
    KEEP(sdk/object015.o(.text.strcmp))
    __hr_sdk_015_096_end = .;
    . = ALIGN(2);
    __hr_sdk_015_097_start = .;
    KEEP(sdk/object015.o(.text.strlen))
    __hr_sdk_015_097_end = .;
    . = ALIGN(2);
    __hr_sdk_015_098_start = .;
    KEEP(sdk/object015.o(.text.strcpy))
    __hr_sdk_015_098_end = .;
    . = ALIGN(2);
    __hr_sdk_015_099_start = .;
    KEEP(sdk/object015.o(.text.memmove))
    __hr_sdk_015_099_end = .;
    . = ALIGN(2);
    __hr_sdk_016_100_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_init))
    __hr_sdk_016_100_end = .;
    . = ALIGN(2);
    __hr_sdk_016_101_start = .;
    KEEP(sdk/object016.o(.text.valid))
    __hr_sdk_016_101_end = .;
    . = ALIGN(2);
    __hr_sdk_016_102_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_start))
    __hr_sdk_016_102_end = .;
    . = ALIGN(2);
    __hr_sdk_016_103_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_stop))
    __hr_sdk_016_103_end = .;
    . = ALIGN(2);
    __hr_sdk_016_104_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_set_gain))
    __hr_sdk_016_104_end = .;
    . = ALIGN(2);
    __hr_sdk_016_105_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_push))
    __hr_sdk_016_105_end = .;
    . = ALIGN(2);
    __hr_sdk_016_106_start = .;
    KEEP(sdk/object016.o(.text.tail_frame))
    __hr_sdk_016_106_end = .;
    . = ALIGN(2);
    __hr_sdk_016_107_start = .;
    KEEP(sdk/object016.o(.text.next_music_frame))
    __hr_sdk_016_107_end = .;
    . = ALIGN(2);
    __hr_sdk_016_108_start = .;
    KEEP(sdk/object016.o(.text.add_music))
    __hr_sdk_016_108_end = .;
    . = ALIGN(2);
    __hr_sdk_016_109_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_mix))
    __hr_sdk_016_109_end = .;
    . = ALIGN(2);
    __hr_sdk_016_110_start = .;
    KEEP(sdk/object016.o(.text.add_packed_music))
    __hr_sdk_016_110_end = .;
    . = ALIGN(2);
    __hr_sdk_016_111_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_mix_packed))
    __hr_sdk_016_111_end = .;
    . = ALIGN(2);
    __hr_sdk_016_112_start = .;
    KEEP(sdk/object016.o(.text.hr_bt_pcm_get_status))
    __hr_sdk_016_112_end = .;
    . = ALIGN(2);
    __hr_sdk_017_113_start = .;
    KEEP(sdk/object017.o(.text.hr_bt_feed_sbc))
    __hr_sdk_017_113_end = .;
    . = ALIGN(2);
    __hr_sdk_018_114_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_init))
    __hr_sdk_018_114_end = .;
    . = ALIGN(2);
    __hr_sdk_018_115_start = .;
    KEEP(sdk/object018.o(.text.valid))
    __hr_sdk_018_115_end = .;
    . = ALIGN(2);
    __hr_sdk_018_116_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_discontinuity))
    __hr_sdk_018_116_end = .;
    . = ALIGN(2);
    __hr_sdk_018_117_start = .;
    KEEP(sdk/object018.o(.text.check_frames))
    __hr_sdk_018_117_end = .;
    . = ALIGN(2);
    __hr_sdk_018_118_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_accept))
    __hr_sdk_018_118_end = .;
    . = ALIGN(2);
    __hr_sdk_018_119_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_peek))
    __hr_sdk_018_119_end = .;
    . = ALIGN(2);
    __hr_sdk_018_120_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_decode))
    __hr_sdk_018_120_end = .;
    . = ALIGN(2);
    __hr_sdk_018_121_start = .;
    KEEP(sdk/object018.o(.text.hr_bt_media_drain))
    __hr_sdk_018_121_end = .;
    . = ALIGN(4);
    __hr_sdk_001_008_start = .;
    KEEP(sdk/object001.o(.rodata.balloc))
    __hr_sdk_001_008_end = .;
    . = ALIGN(4);
    __hr_sdk_002_019_start = .;
    KEEP(sdk/object002.o(.rodata.cst16))
    __hr_sdk_002_019_end = .;
    . = ALIGN(1);
    __hr_sdk_002_020_start = .;
    KEEP(sdk/object002.o(.rodata.cst32))
    __hr_sdk_002_020_end = .;
    . = ALIGN(1);
    __hr_sdk_005_033_start = .;
    KEEP(sdk/object005.o(.rodata.str1.1))
    __hr_sdk_005_033_end = .;
    . = ALIGN(2);
    __hr_sdk_005_035_start = .;
    KEEP(sdk/object005.o(.rodata.cst8))
    __hr_sdk_005_035_end = .;
    . = ALIGN(1);
    __hr_sdk_005_036_start = .;
    KEEP(sdk/object005.o(.rodata.cst4))
    __hr_sdk_005_036_end = .;
    . = ALIGN(1);
    __hr_sdk_005_037_start = .;
    KEEP(sdk/object005.o(.rodata.band_values))
    __hr_sdk_005_037_end = .;
    . = ALIGN(1);
    __hr_sdk_006_049_start = .;
    KEEP(sdk/object006.o(.rodata.cst4))
    __hr_sdk_006_049_end = .;
    . = ALIGN(1);
    __hr_sdk_006_050_start = .;
    KEEP(sdk/object006.o(.rodata.band_values))
    __hr_sdk_006_050_end = .;
    . = ALIGN(4);
    __hr_sdk_006_051_start = .;
    KEEP(sdk/object006.o(.rodata.SpecializedReadSamples))
    __hr_sdk_006_051_end = .;
    . = ALIGN(1);
    __hr_sdk_008_054_start = .;
    KEEP(sdk/object008.o(.rodata.str1.1))
    __hr_sdk_008_054_end = .;
    . = ALIGN(4);
    __hr_sdk_008_055_start = .;
    KEEP(sdk/object008.o(.rodata.OI_CODEC_SBC_FreqText))
    __hr_sdk_008_055_end = .;
    . = ALIGN(4);
    __hr_sdk_008_056_start = .;
    KEEP(sdk/object008.o(.rodata.OI_CODEC_SBC_ModeText))
    __hr_sdk_008_056_end = .;
    . = ALIGN(4);
    __hr_sdk_008_057_start = .;
    KEEP(sdk/object008.o(.rodata.OI_CODEC_SBC_SubbandsText))
    __hr_sdk_008_057_end = .;
    . = ALIGN(4);
    __hr_sdk_008_058_start = .;
    KEEP(sdk/object008.o(.rodata.OI_CODEC_SBC_BlocksText))
    __hr_sdk_008_058_end = .;
    . = ALIGN(4);
    __hr_sdk_008_059_start = .;
    KEEP(sdk/object008.o(.rodata.OI_CODEC_SBC_AllocText))
    __hr_sdk_008_059_end = .;
    . = ALIGN(1);
    __hr_sdk_009_066_start = .;
    KEEP(sdk/object009.o(.rodata.crc8_narrow))
    __hr_sdk_009_066_end = .;
    . = ALIGN(4);
    __hr_sdk_009_067_start = .;
    KEEP(sdk/object009.o(.rodata.dequant_long_scaled))
    __hr_sdk_009_067_end = .;
    . = ALIGN(4);
    __hr_sdk_009_068_start = .;
    KEEP(sdk/object009.o(.rodata.dequant_long_unscaled))
    __hr_sdk_009_068_end = .;
    . = ALIGN(1);
    __hr_sdk_009_069_start = .;
    KEEP(sdk/object009.o(.rodata.cst4))
    __hr_sdk_009_069_end = .;
    . = ALIGN(1);
    __hr_sdk_009_070_start = .;
    KEEP(sdk/object009.o(.rodata.band_values))
    __hr_sdk_009_070_end = .;
    . = ALIGN(2);
    __hr_sdk_009_071_start = .;
    KEEP(sdk/object009.o(.rodata.cst8))
    __hr_sdk_009_071_end = .;
    . = ALIGN(1);
    __hr_sdk_010_073_start = .;
    KEEP(sdk/object010.o(.rodata.str1.1))
    __hr_sdk_010_073_end = .;
    . = ALIGN(4);
    __hr_sdk_013_084_start = .;
    KEEP(sdk/object013.o(.rodata.dec_window_4))
    __hr_sdk_013_084_end = .;
    . = ALIGN(4);
    __hr_sdk_013_085_start = .;
    KEEP(sdk/object013.o(.rodata.SynthFrame4SB))
    __hr_sdk_013_085_end = .;
    . = ALIGN(4);
    __hr_sdk_013_086_start = .;
    KEEP(sdk/object013.o(.rodata.SynthFrame8SB))
    __hr_sdk_013_086_end = .;
    . = ALIGN(4);
    __hr_sdk_014_092_start = .;
    KEEP(sdk/object014.o(.rodata.cst16))
    __hr_sdk_014_092_end = .;
    . = ALIGN(4);
    __hr_sdk_018_122_start = .;
    KEEP(sdk/object018.o(.rodata.cst16))
    __hr_sdk_018_122_end = .;
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_create_zero))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_pend))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_post_effect))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_clear_effect))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_taskq_wait))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_taskq_post))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_task_create_null))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_task_create_registered_null))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_current_task_name))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_mutex_create_effect))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_mutex_wait))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_mutex_post_effect))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_delay_ticks))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_local_irq_disable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_local_irq_enable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_malloc))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_free))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_sys_timer_add))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_sys_timer_del))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_sys_timeout_add))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_sys_timeout_del))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_current_task))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_mutex_create_compat))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_os_mutex_delete_effect))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_ram_malloc_5740))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_ram_free))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_local_disable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_local_enable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_system_disable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_system_enable))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_disabled))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_in_context_bool))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_in_context_exact))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_request_no_override))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_bt_resident_irq_unrequest_index))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.bt_stack_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.classic_lmp_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.hr_ble_command_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.classic_rf_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.crypto_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.ble_rf_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.classic_lmp_auth_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.crypto_bigint_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.classic_tws_code))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.delay))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.wlc_wreg))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.wlc_pti_wreg))
    . = ALIGN(2);
    KEEP(bt-runtime.o(.text.hr_audio_avdtp_receiver_stop))
    . = ALIGN(4);
    sdp_record_item_begin = .;
    KEEP(bt-runtime.o(.sdp_record_item))
    sdp_record_item_end = .;
    . = ALIGN(4);
    KEEP(bt-runtime.o(.bt_sleep))
    . = ALIGN(4);
    a2dp_event_handler_begin = .;
    KEEP(bt-runtime.o(.a2dp_event_handler))
    a2dp_event_handler_end = .;
    . = ALIGN(4);
    a2dp_sink_media_codec_begin = .;
    KEEP(bt-runtime.o(.a2dp_sink_media_codec))
    a2dp_sink_media_codec_end = .;
    . = ALIGN(4);
    KEEP(bt-runtime.o(.crypto_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.lp_target))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.a2dp_source_media_codec))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.ble_att_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.tws_func_stub))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.classic_lmp_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.link_task_const))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.ble_hci_const))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.classic_lmp_auth_const))
    . = ALIGN(4);
    KEEP(bt-runtime.o(.sys_event.tws_event))
    . = ALIGN(1);
    KEEP(bt-runtime.o(.LOG_TAG_CONST))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.hr_audio_owner_init))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.enter))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.hr_audio_owner_set_output_guard))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.hr_audio_owner_start))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.hr_audio_owner_work))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.timer_work))
    . = ALIGN(2);
    KEEP(00-audio_owner.o(.text.hr_audio_owner_stop))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_task_context))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_irq_context))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_init))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_control))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_gain))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_room))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_publish))
    . = ALIGN(2);
    KEEP(01-audio_handoff.o(.text.hr_audio_handoff_render))
    . = ALIGN(2);
    KEEP(02-audio_output_hook.o(.text.hr_audio_output_hook_install))
    . = ALIGN(2);
    KEEP(02-audio_output_hook.o(.text.hr_audio_output_hook_callback))
    . = ALIGN(2);
    KEEP(02-audio_output_hook.o(.text.hr_audio_output_hook_check))
    . = ALIGN(2);
    KEEP(02-audio_output_hook.o(.text.hr_audio_output_hook_restore))
    . = ALIGN(2);
    KEEP(02-audio_output_hook.o(.text.hr_audio_output_hook_detach))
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
    a2dp_sink_media_probe_begin = .;
    a2dp_sink_media_probe_end = .;
    hyperrig_mini_c_end = .;
  }
  /* The end of the flash code: the protection set-up of the MINI changes bounds the flash execution range with it. */
  hyperrig_mini_append_end = LOADADDR(.append) + SIZEOF(.append);
  /* The RAM image, compressed: mini/product/unpack.c. Data, read once at the start, behind the flash code. */
  .packed ALIGN(hyperrig_mini_append_end, 4) : AT(ALIGN(hyperrig_mini_append_end, 4)) { KEEP(packed/*.o(.packed)) }
  hyperrig_ram_packed = LOADADDR(.packed);
  hyperrig_ram_packed_end = LOADADDR(.packed) + SIZEOF(.packed);
  /DISCARD/ : { *(.comment) *(.note*) *(.llvm*) *(.debug*) *(.eh_frame) }
}
ASSERT(hyperrig_mini_guard_end - hyperrig_mini_guard_start < 1024, "Unexpected entry guard size")

hr_blecmd = hr_bt_app_legacy_command;
