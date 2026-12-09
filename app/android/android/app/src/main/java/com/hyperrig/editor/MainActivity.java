package com.hyperrig.editor;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(FileSavePlugin.class);
        registerPlugin(ServiceHttpPlugin.class);
        registerPlugin(PiFindPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
