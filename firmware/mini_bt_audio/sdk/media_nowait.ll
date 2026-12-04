@log_tag_const_i_LMP = external constant i8, align 1
@CONFIG_BTCTLER_TWS_ENABLE = external constant i32, align 4

define i32 @hr_audio_sdk_get_packet_nowait(i8** %frame) nounwind section ".bt_stack_code" {
entry:
  store i8* null, i8** %frame, align 4
  %mutual = load i8, i8* @a2dp_mutual_support, align 1
  %logging = load i8, i8* @log_tag_const_i_LMP, align 1
  %flags = or i8 %mutual, %logging
  %flagged = icmp ne i8 %flags, 0
  %tws = load i32, i32* @CONFIG_BTCTLER_TWS_ENABLE, align 4
  %tws_enabled = icmp ne i32 %tws, 0
  %unsupported = or i1 %flagged, %tws_enabled
  br i1 %unsupported, label %reject, label %check
check:
  %conn = load i8*, i8** @current_conn, align 4
  %absent = icmp eq i8* %conn, null
  br i1 %absent, label %reject, label %get
get:
  %chan = load i8*, i8** @channel, align 4
  %length = call i32 @lmp_private_get_sbc_packet(i8* %chan, i8** %frame, i32 0)
  ret i32 %length
reject:
  ret i32 -22
}
