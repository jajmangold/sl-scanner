# HY300 Ultra (Allwinner H723, Android 14 userdebug) -> scanner-ready. Runs ON the projector as root.
#   adb connect <ip>:5555 ; adb push board/hy300-prep.sh /data/local/tmp/ ; adb shell sh /data/local/tmp/hy300-prep.sh ; adb reboot
# Idempotent. Re-run after a factory reset or firmware update. Undo an app: pm enable --user 0 <pkg>.
# Git Bash: export MSYS_NO_PATHCONV=1 first or adb push mangles /data/... into a Windows path.

echo "== disable bloat (reversible)"
# KEEP: com.jm.jmlauncher (framework launches HOME.JM -> it; disabling = stuck on FallbackHome),
#       com.bozee.usbdisplay (THE Miracast receiver; com.softwinner.miracastReceiver is unused),
#       com.eusfu.launcher, com.htc.luminaos (settings), com.softwinner.tcorrection (keystone UI).
for p in com.eusfu.appstore com.softwinner.update com.htc.clearmemory com.htc.screensaver com.clap.netflix \
         com.mobisystems.office com.fb com.define.shellservice com.android.dreams.basic com.android.music; do
  printf '%s: ' $p; pm disable-user --user 0 $p 2>&1 | tail -1
done
pm enable --user 0 com.jm.jmlauncher >/dev/null
cmd package set-home-activity com.eusfu.launcher/.activity.DesktopActivity >/dev/null

echo "== keystone -> identity (no resampling)"
for c in lbx lby ltx lty rbx rby rtx rty; do
  setprop persist.display.keystone_$c 0; setprop persist.keystone.ver.$c 0
  setprop persist.keystone.manual.$c 0;  setprop persist.keystone.mix.$c 0
done
setprop persist.keystone.horizontal.degree 0; setprop persist.keystone.vertical.degree 0
setprop persist.display.keystone_zoom_h 100.0; setprop persist.display.keystone_zoom_v 100.0
setprop persist.keystone.zoom.percent 100; setprop persist.sys.auto.trapezoid false
setprop persist.vendor.hwc.keystone.debug 0,0,0,0,0,0,0,0   # what HWC actually applies at boot

echo "== never sleep / blank"
setprop persist.screen.saver.sleep false
settings put secure screensaver_enabled 0; settings put secure screensaver_activate_on_sleep 0
settings put secure screensaver_activate_on_dock 0; settings put secure sleep_timeout -1
settings put system screen_off_timeout 2147483647; settings put global stay_on_while_plugged_in 7
settings put global ota_disable_automatic_update 1

echo "== picture quality neutral: no DCI/TNR/SNR/sharpen/black-ext (tvserver reads at boot)"
f=/data/vendor/tvconfig/pqcontrol_custom_setting.xml
cat > $f <<'X'
<custom_setting>
    <current_source_type tvin="4"/>
    <current_data cvbs_pedestal_mode="0" brightness="50" contrast="50" saturation="50" hue="50" sharpness="0" backlight="100" colortemperature="0" gamma="3" tnr="0" snr="0" dci="0" blackextenstion="0" device_mode="2"/>
    <current_mode video_mode="sdr_mode" mode_videodec="custom"/>
    <system_mode name="INVALID"/>
    <custom_videodec brightness="50" contrast="50" saturation="50" hue="50" sharpness="0" backlight="100" colortemperature="0" gamma="3" tnr="0" snr="0" dci="0" blackextenstion="0" device_mode="0"/>
</custom_setting>
X
chmod 600 $f; chown root:root $f
echo "done - reboot to apply keystone + PQ"
