#!/system/bin/sh
# Runs at boot from scanner.rc (root). Blocks the vendor phone-home that hosts can't catch (hardcoded IPs).
# NOT blocked: remote.usbdisplay.cn / 47.99.216.236:8092 = Bozee Miracast receiver; may licence-check.
for ip in 120.26.86.122 8.138.18.183 123.207.77.74; do
  iptables -C OUTPUT -d $ip -j REJECT 2>/dev/null || iptables -I OUTPUT -d $ip -j REJECT
done
# Re-assert scanner display state in case the vendor UI touched it.
setprop persist.sys.auto.trapezoid false
setprop persist.screen.saver.sleep false
