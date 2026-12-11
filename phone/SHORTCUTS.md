# iPhone Shortcuts for Inky

Follow this with the phone in your hand. Allow about 20 minutes for the whole thing. Do the parts in order: if part 1 fails, nothing after it will work.

Wording is iOS 17/18. On iOS 16 and older, "Run Immediately" is the **Ask Before Running** toggle (turn it off, then tap **Don't Ask**).

**Mac IP.** Below it's written `172.20.10.2`, which is usually the MacBook when it joins the iPhone's **Personal Hotspot**. `scripts/run.sh` prints the real one (or run `ipconfig getifaddr en0`); type that instead everywhere you see `172.20.10.2`. Write it on the whiteboard.

| What | How many | Time |
|---|---|---|
| 1. Ping test | 1 shortcut | 2 min |
| 2. `Inky Open` and `Inky Close` | 2 shortcuts | 8 min |
| 3. App automations | 2 per app (TikTok first) | 1 min each |
| 4. NFC tag + Focus | 1 automation | 3 min |

---

## 0. Before you start (Mac)

1. Server running on all interfaces: `scripts/run.sh` (it opens Inky.app if it's built, otherwise starts `uvicorn server.main:app --host 0.0.0.0 --port 8000` itself).
2. Network, first that works:
   - **iPhone Personal Hotspot** (first choice). iPhone: Settings > Personal Hotspot > Allow Others to Join on. Mac: join that Wi-Fi. The Mac gets a `172.20.10.x` address.
   - **Same hotspot over a USB cable.** Plug the iPhone into the Mac with Personal Hotspot on. No Wi-Fi needed, so a crowded room can't break it. The address is still `172.20.10.x`; `scripts/run.sh` prints it.
   - **Mac Internet Sharing** (System Settings > General > Sharing > Internet Sharing). It only shares Wi-Fi out if the Mac has a wired connection in, so it needs an Ethernet adapter. The Mac is usually `192.168.2.1`.
   - **Venue Wi-Fi.** Often blocks device-to-device traffic.
3. macOS firewall. If it's on (System Settings > Network > Firewall), macOS asks *"Do you want the application "Python" (or "Inky") to accept incoming network connections?"* the first time the phone connects: click **Allow**. Missed it? System Settings > Network > Firewall > **Options...** > set Python / Inky to **Allow incoming connections**.
4. Quick check from the phone: open Safari, go to `http://172.20.10.2:8000/ping`. You should see `{"ok":true}`.

---

## 1. Ping test (the "is the link alive" button)

1. **Shortcuts** app > **Shortcuts** tab > **+** (top right).
2. Tap the name at the top > **Rename** > `Inky Ping`.
3. Search actions: **Get Contents of URL**. Tap it to add.
4. Tap the blue **URL** field and type `http://172.20.10.2:8000/ping`.
5. Search: **Show Result**. Add it (it picks up *Contents of URL* by itself).
6. Tap **Done**, then tap the `Inky Ping` tile to run it.
7. iOS asks *"Shortcuts" would like to find and connect to devices on your local network*: tap **Allow**.

**Works when** a box shows `{"ok": true}`.
If you tapped Don't Allow: Settings > Privacy & Security > **Local Network** > **Shortcuts** on.

---

## 2. The two helper shortcuts

Every app automation calls these, so the real logic lives in one place. The automation passes the app name in as the **Shortcut Input**.

### 2a. `Inky Open`

**+** > rename to `Inky Open`. Add these actions in order:

1. **Get Contents of URL**. In the URL field type `http://172.20.10.2:8000/phone?app=`, then tap **Shortcut Input** in the variable bar above the keyboard (or long-press > **Select Variable** > **Shortcut Input**), then type `&event=open`.
   Method stays **GET**.
2. **Get Dictionary Value**. Set it to: Get **Value** for **Key** `wait` in **Contents of URL**.
3. **Wait**. Tap the number > **Select Variable** > **Dictionary Value**.
   If it won't take a variable, type `5` (demo mode) or `10` (normal).
4. **Get Contents of URL**: `http://172.20.10.2:8000/phone/verdict?app=` + **Shortcut Input**. Method **GET**.
5. **Get Dictionary Value**: Get **Value** for **Key** `say` in **Contents of URL**. It should point at the Contents of URL from step 4, which is the default.
6. **Speak Text**: speaks **Dictionary Value**. Leave *Wait Until Finished* on. An empty value just stays silent.
7. **Get Dictionary Value**: Get **Value** for **Key** `action` in... **tap the input and choose Contents of URL (the one from step 4)**. By default it points at Speak Text, which is wrong.
8. **If**: **Dictionary Value** **is** `bounce`.
9. Inside the If: **Open URLs** `http://172.20.10.2:8000/` (Inky's angry face and timer).
   Or use **Open App** with your study app instead, if you prefer that bounce.
10. Leave **Otherwise** empty. **End If** is added for you.

Tap **Done**.

### 2b. `Inky Close`

**+** > rename to `Inky Close`. One action:

1. **Get Contents of URL**: `http://172.20.10.2:8000/phone?app=` + **Shortcut Input** + `&event=close`.

Tap **Done**.

---

## 3. App automations (one Open and one Close per app)

Do **TikTok first** (it's the demo app), then Instagram, YouTube, Reddit, X, Snapchat if there's time.

Make one automation per app. If you pick several apps in one automation, Inky can't tell which one opened and can't name it in the roast.

### Open automation (repeat for each app)

1. **Automation** tab > **+** (or **New Automation**).
2. Scroll to **App** and tap it.
3. **App** > **Choose** > tick **TikTok** > **Done**.
4. Tick **Is Opened** only.
5. Select **Run Immediately**. Turn **Notify When Run** off.
6. **Next** > **New Blank Automation**.
7. Add **Text** and type the app name exactly: `TikTok` (then `Instagram`, `YouTube`, `Reddit`, `X`, `Snapchat`).
8. Add **Run Shortcut** > tap **Shortcut** > choose `Inky Open`. Its input is the Text from step 7, which is the default.
9. **Done**.

### Close automation (repeat for each app)

Same as above, but in step 4 tick **Is Closed** only, and in step 8 choose `Inky Close`.

**Works when** opening TikTok makes the phone speak within about 6 s in demo mode (11 s normal), and opening then closing it inside 5 s stays silent. At the second slip, the phone jumps to Inky's page.

---

## 4. NFC tag: start and end a session, switch Focus

Needs an iPhone XS or newer. Any NFC sticker works (NTAG213/215).

1. **Automation** tab > **+** > **NFC**.
2. **NFC Tag** > **Scan** > hold the sticker against the top back edge of the phone.
3. Name it `Inky` > **OK**.
4. **Run Immediately**, **Notify When Run** off > **Next** > **New Blank Automation**.
5. **Get Contents of URL**: `http://172.20.10.2:8000/toggle`. Tap the **>** arrow (Show More) > **Method** > **POST**. Leave the body empty.
6. **Get Dictionary Value**: Get **Value** for **Key** `focus` in **Contents of URL**.
7. **If**: **Dictionary Value** **is** `on`.
8. Inside the If: **Set Focus** > *Turn* **Do Not Disturb** **On** *until* **Turned Off**.
9. In **Otherwise**: **Set Focus** > *Turn* **Do Not Disturb** **Off**.
10. **Done**.

Stick the tag somewhere you have to stand up to reach.

**Works when** tap 1 starts a session (the laptop says *"What are we working on?"*) and turns Do Not Disturb on; tap 2 starts the bargain; tap 3 within 20 s ends it and turns Focus off.

Do Not Disturb doesn't mute Speak Text, but turn the phone's **media volume** up.

---

## Test it from the Mac

These make exactly the same calls as the phone, in the same order, so you can tell a phone problem from a server problem:

On the Mac itself the tools default to `http://127.0.0.1:8000`, not `localhost`: `localhost` can try IPv6 `::1` first, the server only listens on IPv4, and every new connection then loses 1-2 s. The phone always uses the LAN address.

```bash
.venv/bin/python watcher/replay.py phone TikTok                  # open > wait > verdict > speak/bounce > close
.venv/bin/python watcher/replay.py phone TikTok --close-early    # closed inside the grace: expect say "" and action none
.venv/bin/python watcher/replay.py phone TikTok --server http://172.20.10.2:8000   # through the LAN address
```

If the Mac test works and the phone doesn't, the problem is the network or the firewall, not the Shortcut logic.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| *Could not connect to the server* / times out | Server not on `--host 0.0.0.0`; macOS firewall blocking Python or Inky (part 0, step 3); wrong IP. Open `http://<ip>:8000/ping` in Safari to check. |
| Mac-side calls take 1-2 s each (replay, watcher, browser) | Something is using `http://localhost:8000`. Use `http://127.0.0.1:8000` (the default everywhere now). |
| Works on hotspot, not on venue Wi-Fi | Venue Wi-Fi blocks device-to-device traffic (client isolation). Use the iPhone's Personal Hotspot (Wi-Fi or USB cable). Don't fight it. |
| Which IP is the Mac? | `ipconfig getifaddr en0` (Wi-Fi). On USB tethering the interface has another name: `scripts/run.sh` lists every address. |
| Personal Hotspot greyed out or won't turn on | iOS ties it to cellular data. Turn it on before you go offline, or follow the offline note in the demo script. |
| Shortcut asks "Allow ... to connect to devices on your local network?" again, or fails silently | Settings > Privacy & Security > Local Network > Shortcuts **on**. |
| Automation pops a banner or asks to confirm | Edit the automation: **Run Immediately** and **Notify When Run** off. On iOS 16: **Ask Before Running** off > **Don't Ask**. Check again after any iOS prompt. |
| Phone speaks nothing at all | Is a session running? Inky stays quiet outside a session (tap the tag or press Start in the UI first). Media volume up. Then run `replay.py phone TikTok` on the Mac: if `say` is empty there too, it's the server, not the phone. |
| Phone speaks but never bounces | Step 7 of `Inky Open` points at the wrong input. It must read `action` from the **verdict** Contents of URL. |
| Wrong app name in the roast | The Text in that app's automation is misspelled. |
| IP changed | Edit the IP in 6 places: `Inky Ping`, `Inky Open` (3 URLs), `Inky Close`, the NFC automation. |
