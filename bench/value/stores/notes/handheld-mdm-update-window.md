---
name: handheld-mdm-update-window
description: "The device manager pushes app updates only Tuesday 02:00-04:00 local; the app sends its version in the X-App-Version header on every sync."
metadata:
  node_type: memory
  type: reference
---

App releases reach the handhelds through the device manager during a weekly window, Tuesday 02:00-04:00 depot time. Devices that are off or in a dock without Wi-Fi at that time catch up the following week, so two versions are always live. The app puts its version in X-App-Version on every sync request, and the server logs it; grep the sync log for the header to count devices per version. The server must stay compatible with the previous app version for at least 14 days after any change.
