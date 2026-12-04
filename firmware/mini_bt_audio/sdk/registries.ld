SECTIONS {
  .a2dp_source_media_codec : { a2dp_source_media_codec_begin = .; KEEP(*(.a2dp_source_media_codec)) a2dp_source_media_codec_end = .; }
  .a2dp_sink_media_probe : { a2dp_sink_media_probe_begin = .; KEEP(*(.a2dp_sink_media_probe)) a2dp_sink_media_probe_end = .; }
  .a2dp_sink_media_codec : { a2dp_sink_media_codec_begin = .; KEEP(*(.a2dp_sink_media_codec)) a2dp_sink_media_codec_end = .; }
  .a2dp_event_handler : { a2dp_event_handler_begin = .; KEEP(*(.a2dp_event_handler)) a2dp_event_handler_end = .; }
  .sdp_record_item : { sdp_record_item_begin = .; KEEP(*(.sdp_record_item)) sdp_record_item_end = .; }
} INSERT AFTER .rodata;
