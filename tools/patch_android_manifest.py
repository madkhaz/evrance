"""Lets the Android app reach the local backend over plain http (10.0.2.2:8000).
Adds the INTERNET permission and usesCleartextTraffic="true" if they are missing."""
import pathlib, sys
p = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "android/app/src/main/AndroidManifest.xml")
if not p.exists():
    print("    no AndroidManifest.xml found, skipped"); sys.exit(0)
s = p.read_text(encoding="utf-8"); changed = False
if "android.permission.INTERNET" not in s:
    s = s.replace("<application", '<uses-permission android:name="android.permission.INTERNET"/>\n    <application', 1); changed = True
if "usesCleartextTraffic" not in s:
    s = s.replace("<application", '<application android:usesCleartextTraffic="true"', 1); changed = True
if changed:
    p.write_text(s, encoding="utf-8"); print("    AndroidManifest.xml updated (internet + local http allowed)")
else:
    print("    AndroidManifest.xml already allows local http")
