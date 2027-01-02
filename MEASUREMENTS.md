# MirrorDash — Measurements

The measurements and checks behind decisions in [ARCHITECTURE.md](ARCHITECTURE.md), kept apart so the decisions stay short. Each part names the decision it belongs to. They are records of what was seen on a date, on that hardware and software: measure again before relying on one for a new decision.

## Video on a Pi 3

Behind ARCHITECTURE #32 (a lean GStreamer in the image, video played outside the browser) and #33.

* **Video must be fullscreen**: only then does wlroots put the decoded frames straight on a display plane (the Pi's hardware scaler does the scaling, as in Kodi) instead of compositing them with the mirror's page on the GPU. Measured on the Pi 3B: SVT 540p, 720p and 1080p at 50 fps, 0 dropped, fullscreen (the plane shows `YU12` in `/sys/kernel/debug/dri/0/state`); in a window, 540p dropped about one frame a second and 720p reached 35–40 fps. Decoding alone (`fakesink`) holds 50 fps at 720p, so the decoder was never the limit. A 50 fps stream on a 60 Hz screen still jerks every fifth frame: switch the screen to 50 Hz while playing (`wlr-randr --mode …@50Hz`, only a mode the screen lists, and back afterwards).
* **Video in a window** is composited by labwc on the GPU, and that holds 50 fps only while the page behind is still: a blank page dropped 2 frames in 40 s, but a page that changes one number a second drops about one frame per change (39–55 in 40 s, the clock's seconds on the mirror page gave 26). Every repaint of the page takes the Pi 3's GPU long enough for labwc to miss a video frame. Painting the page on the CPU (`WEBKIT_SKIA_ENABLE_CPU_RENDERING=1`) brought it to 15–21; WebKit's damage features (`--features=+PropagateDamagingInformation,+UnifyDamagedRegions`) made no clear difference. labwc doesn't put windows on display planes (wlroots' `wlr_output_layer` is unstable and unused), so a smooth window needs the page to hold still while a video plays. Weston 14.0.2 (Trixie) does put windows on planes: tested in RAM on the mirror (2026-10-20), with the desktop shell, the video window (`YU12`, 960×540) and Cog's page each got their own plane, and the ticking page cost 6–8 dropped frames in 35 s instead of 39–55. Its desktop shell crashed at once in the plane code (`drm_output_find_plane_for_view: Assertion 'fb' failed`) with a plain background colour, and ran with a background image. Weston has no `wlr-randr` (rotation, resolution and screen off at runtime) and lets no client place its own window. What decides it under labwc is how much of the page the GPU redraws, and at what resolution. Measured on 2026-10-21 with the real mirror page (only the clock, with seconds), SVT1 at 360p in a quarter-width window in the bottom right corner, 90 s each: 1920×1080@50 dropped 67 frames (1.5 %), 1280×720@50 (the monitor scales up) dropped 5, and 1920×1080@50 with the clock's seconds off dropped 11 (0.25 %). The whole Pi used 8–15 % CPU and stayed at 60–62 °C in all three, so the limit is the GPU's time, not the CPU. The window is placed with a labwc window rule on its app id, which is the program's name (`gst-launch-1.0` for gst-launch; `g_set_prgname` sets it in a player of our own), not a GStreamer name; without a matching rule labwc centres the window at the video's own size. A player must take only the video and audio from SVT's playlist: with the subtitle rendition left unlinked, `uridecodebin3` sometimes hung in preroll.
* **Video inside the page** works once WebKit can reach the decoder. Tested with the sandbox off (`WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1`, a few minutes, our own page; 2026-10-20): `<video>` with hls.js used `v4l2h264dec` and dropped 0 frames at 540p, 720p and SVT1 1080p, also with a number ticking on the page. The web process used 60–80 % CPU (120 % at 1080p) and the Pi reached 75 °C. SVT2 at 1080p dropped 31 %, so 720p is the safe level. With the sandbox on, the decoder isn't visible and WebKit decodes in software. The reason: WebKit 2.48 (Trixie) binds only `/dev/video0`–`video2` and `/dev/media0` into the sandbox, and the Pi's decoder is `/dev/video10`. WebKit binds every V4L2 node from 2.52 on ([bug 311007](https://bugs.webkit.org/show_bug.cgi?id=311007); 2.54 is in forky, not in Trixie or its backports). Loading the decoder as `/dev/video0` (`bcm2835_codec decode_video_nr=0`) is enough: tested with the sandbox on, WebKit then used `v4l2h264dec`. The frames that come late show only with `requestVideoFrameCallback` (`getVideoPlaybackQuality` said 0 dropped while a viewer saw the hitches): at 720p, gaps over 45 ms came about every two seconds with a still page and about once a second with a number ticking each second. Putting the number on its own layer, changing it right after a video frame, or painting on the CPU didn't remove them. The web process used 75–88 % CPU at 720p, most of it the hls.js/MSE path (75 °C). WebKit's own HLS (no hls.js) is off in 2.48 unless `WEBKIT_GST_ENABLE_HLS_SUPPORT=1`, and then takes only the old `hlsdemux` (plugins-bad), not `hlsdemux2`, also with `WEBKIT_GST_USE_PLAYBIN3=1`. With it, and with `deinterlace`, `videofilter` and `audiofx` added (`Missing element 'deinterlace'` otherwise), SVT played at about 8 % CPU on `v4l2h264dec`, but the picture stayed on its first frame while the time ran on; without the audio and subtitle renditions too. That path is a dead end on 2.48. Sound still needs a tap: WebKit pauses video that unmutes by itself.
* **Sources and sound**: SVT's channels come from `https://api.svt.se/video/ch-svt1` (`svt2`, …): HLS without DRM, geo-blocked to Sweden, every variant from 252p to 1080p at 50 fps, with audio and subtitles as separate renditions. Sveriges Radio is a plain MP3/AAC stream (`https://www.sverigesradio.se/topsy/direkt/srapi/132.mp3` redirects to `live1.sr.se`; about 8 % CPU). Set the volume on the hearing scale (`amixer -M -c Headphones sset PCM 35%`): the raw scale's 20 % is −81 dB, silent. The admin page's volume does that on every card (`_apply_volume`): plain `amixer sset` reaches only card 0, which on the Pi is HDMI. Measured on the mirror (2026-11-03): the jack (`Headphones`, card 1) has 8 subdevices mixed by the VideoCore, so several modules play at once; HDMI (`vc4hdmi`) has one, no mixer controls (volume in GStreamer) and takes `hdmi:CARD=vc4hdmi,DEV=0` or `plughw`. It plays without error to a screen without speakers (the S24D300's ELD has `sad_count 0`), so a module can't tell it's silent. The volume lives in the RAM root and is lost at a restart. The Pi 3's 3.5 mm output is PWM and a little noisy.
* **Other compositors and strategies**: Set-top boxes running WPE (RDK, Metrological) use hole punch: the page draws a transparent hole at the `<video>` and a platform sink (`westerossink` under the Westeros compositor) puts the picture on a plane under it, at the rectangle WebKit passes it. Trixie's WPE 2.48 has it built in (`WEBKIT_GST_HOLE_PUNCH_QUIRK=westeros`), but Westeros isn't in Debian (not tried). Kodi owns DRM itself and puts its menus and the video on separate planes, which is why it plays smoothly. Cage is wlroots like labwc, so it costs the same, and it shows one client at a time. Pure DRM (`cog -P drm` beside `mpv --vo=drm`) can't work: only one process can be DRM master, and the screen can then only be turned off over CEC. vc4 rotates planes only 0°/180°, so on a portrait mirror (90°) video always goes through the GPU, whatever the compositor (not measured).

### Video in the page and in an own window, WPE 2.54 (2026-11-13)

Pi 3B, test version `v0.16.0-os2`, WPE WebKit 2.54.2, GStreamer 1.26.2, labwc 0.20.2, screen 1920×1080@60, the normal mirror page running, 720p50 H.264 clip with AAC audio unless said otherwise. CPU is in % of one core (4 cores). A gap in the page = a frame more than 45 ms late (`requestVideoFrameCallback`), counted per 30 s run; a gap in the own window = a cluster of 2 or more frames the sink dropped, after the first 3 s, given per 10 s. The two counts are not the same measure. The kit's limits are 60 % CPU and 1 gap per 10 s. Reports: `results/2026-11-13-root-diagnosis.md` and `results/2026-11-13-planb-own-window.md` in the mirrordash-tv-testkit repo.

**`<video>` in the page.** The decoder is `v4l2h264dec` (hardware) and every frame reaches WebKit's sink (about 1383 samples in 30 s), but with the default settings the card stays black on the compositor's screenshot while the page reports 48 fps (1 run). With `WEBKIT_GST_DMABUF_SINK_DISABLED=1` the video is painted (screenshot and camera, 3 runs). The default path hands over DMABuf `YU12` planes; the switch makes WebKit upload them to a GL external-OES texture. Where the default path loses the frame is not shown (no log at any level checked).

| variant | runs | gaps per 30 s | CPU % | fps |
|---|---|---|---|---|
| switch set | 3 | 25.3 (23–28) | 141.1 (139.0–142.5) | 47.1 (45.4–48.2) |
| switch + `WEBKIT_GST_USE_PLAYBIN3=1` | 3 | 19.7 (14–26) | 134.0 (132.0–135.1) | 45.4 (44.6–47.0) |
| switch, clip without audio track | 2 | 37 / 19 | 119.3 / 118.2 | 45.9 / 47.7 |
| switch + `WEBKIT_GST_USE_VIDEOCONVERT_SCALE=1` | 2 | 23 / 28 | 140.5 / 140.8 | 47.5 / 48.0 |

* Dropped frames (`getVideoPlaybackQuality`) were 0 in every follow-up run. Earlier single runs with the switch gave 33 and 39 gaps and 144–145 % CPU; without it 28–55 gaps and 126–142 %.
* Playbin3: CPU about 7 points lower (ranges do not overlap); gaps not shown to differ (ranges overlap); first frame later (1.9–3.3 s against 1.1–2.8 s).
* Audio track: 22 points less CPU without it (2 runs); the page's `muted` does not remove the audio chain. Gaps did not follow.
* Threads in one run (% of a core): page main thread 20.6, compositor 19.6, GStreamer queue threads about 36, network process 8, launcher 13, audio sink 4.6, decoder 4.1. The other runs have the same shape.
* `WEBKIT_GST_DISABLE_GL_SINK=1`: painted, 1.2 fps (1 run). `WEBKIT_GST_USE_PLAYBIN3=1` alone: not painted (1 run). No software H.264 decoder is in the image.
* Not verified: gap counts vary about 2× between identical runs.

**Own GStreamer window** (`waylandsink`, a Python player as user pi, 30 s runs, window at labwc's default place, the page running). Total = player + screen unit; the idle screen unit alone is 6–8 %.

| variant | runs | total CPU % | dropped / 30 s | gaps per 10 s |
|---|---|---|---|---|
| 720p50, `waylandsink`, no audio | 3 | 22.2–26.0 | 74–107 | 1.5–2.6 |
| 720p50, `glimagesink`, no audio | 3 | 43.4–45.7 | 11–14 | 0.7–1.9 |
| `waylandsink` fullscreen, 720p50 | 2 | 13.0 / 13.6 | 0 / 0 | 0 / 0 |
| `waylandsink` fullscreen, 1080p50 | 2 | 16.3 / 14.1 | 0 / 0 | 0 / 0 |
| `waylandsink` 1080p50 window covering the page | 1 | 14.0 | 0 | 0 |
| `waylandsink` window, 25 fps clip (720p) | 2 | 13.0 / 14.5 | 0 / 0 | 0 / 0 |
| `glimagesink` window, 25 fps clip | 1 | 26.0 | 0 | 11 arrival gaps over 45 ms |

* The page is not still: about every 12 s the screen unit jumps to 20–55 % for 1–2 s, and 55–70 % of the gaps lie on those spikes (`waylandsink` loses 20–40 frames in a row there, `glimagesink` 3–13). Beside the live page the window meets the CPU limit but not the gap limit at 50 fps.
* Fullscreen and covering windows: the screen unit falls to about 2 % (the page stops painting; the cause is inferred). At fullscreen 720p the scanout plane holds the player's `YU12` dmabuf directly (`/sys/kernel/debug/dri/0/state`, 1 run); in every windowed run the plane holds labwc's own `XR24` framebuffer. A compositor screenshot during playback itself causes a gap of 15–17 frames.
* Audio (`waylandsink`, 720p50 window): none 22–26 % total (3 runs), `fakesink` 30.6 / 31.2 (2), ALSA `hdmi:CARD=vc4hdmi,DEV=0` 39.6 / 36.3 (2), playbin3 with audio 47.9 (1). Gaps did not change. No sound was sent to the jack.
* Scaling inside the pipeline (720p to 960×540): `v4l2convert` gst 90 %, total 97–100 %, 4 sink drops (2 runs); with the format left open it chose RGB, gst 81 %, 1370 of 1470 frames dropped (2 runs); `videoscale` after the decoder failed to negotiate with DMABuf (1 run).
* Window placement: `waylandsink` opens a toplevel at the video's size, centred (1280×720 at 320,180), `glimagesink` at 800,420 (partly off screen); neither can set x,y, and `render-rectangle` did nothing. `fullscreen=true` works. A labwc window rule (position, size, no decoration, always on top) put the player exactly where told in a nested labwc 0.20.2 shown in the live session (1 run). SIGSTOP on the player leaves its window on top with the last frame, SIGKILL removes it at once, the page and `screen-kiosk` are unharmed (1 run each).
* HLS (SVT1 playlist from a local file, `playbin3`, 30 s, 1 run each): with audio to ALSA it played at 47 % total CPU and 55 drops; video only, every frame was dropped as late and no picture appeared.
* Memory over 10 start/stop cycles of a 5 s window (1 series): V3D buffers 111236 → 107556 kB, `CmaFree` 43316 → 46944 kB, `cma_alloc_fail` 0, screen unit PSS 145119 → 145279 kB, `MemAvailable` 299460 → 298156 kB; throttled 0x0 throughout.

**Own window in the real session** (2026-11-13, the mirror's own labwc and screen unit, the same player and 720p50 clip, no audio, 30 s runs, first 3 s left out; labwc re-read `rc.xml` on `kill -HUP` without restarting). Rule: `serverDecoration="no" ignoreFocusRequest="yes"`, `MoveTo`, `ResizeTo`, plus `ToggleAlwaysOnTop` in the runs below except A'. "Held" = the page held still by `video_is_playing` (a module announcing it, no `<video>`). Report: `results/2026-11-13-window-real-session.md`.

| variant | runs | gst / screen / total CPU % | dropped per run | gaps per run (per 10 s) |
|---|---|---|---|---|
| A: card 960x540 at 480,270, live page | 3 | 13.4/7.2/20.6, 14.7/6.6/21.3, 14.3/6.6/20.9 | 45 / 42 / 43 | 2 / 2 / 2 (0.74), each 19-23 frames |
| A': card, the core's rule without always-on-top | 1 | 15.7/8.4/24.1 | 76 | 2 (30 and 20 frames) |
| B: card, page held | 3 | 13.6/0.1/13.7, 12.8/0.4/13.2, 13.9/0.1/14.0 | 2 / 3 / 1 | 0 / 0 / 0 |
| D1: 1280x720 unscaled at 320,180, held | 2 | 14.3/0.2/14.4, 14.4/0.1/14.5 | 9 / 8 | 1 / 1 (0.37) |
| D2: 1280x720 unscaled, live page | 2 | 16.5/8.3/24.8, 15.8/8.3/24.1 | 86 / 82 | 9 / 4 (3.3 / 1.5) |

* Placement: the window stood exactly at 480..1440 x 270..810, no title bar, above the page, with and without always-on-top (screenshots, 1 run each); the compositor scaled the 720p video to 960x540. Scaled by the compositor it was cheaper than 1:1 (A total 21 % against D2 24-25 %, dropped 42-55 against 82-86).
* Live page: all 6 gaps in the three A runs lay on a page spike (screen unit 28-41 % every 12 s). The spikes come with the news module's 12 s scroll step (inferred from the module's code: its timer is 12 s at `scroll_speed: slow`, all other modules push every 30 s or slower). Held: the screen unit idled at 0.1-0.4 % and the spikes were gone (observed, 3 runs).
* The page's blank cards while held (calendar rows, name-day, news) were seen in a screenshot during the hold and back after it.
* Not verified: the window following a moved card; HLS beyond the two runs above.

## A module's video player

Behind ARCHITECTURE #34 (the core places a module's video window, the module plays it).

* **For a module's player** (measured 2026-10-21 on the Pi 3 with SVT1): `gst-launch-1.0` doesn't do: its window's app id is its own name, and with SVT's subtitle renditions it hung in preroll (`uridecodebin3`) or waited about 20 s before the first frame (`playbin3`). A small GStreamer player in Python works: `GLib.set_prgname(window.app_id)` for the app id, `playbin3` with `waylandsink` (`fullscreen` from `window.fullscreen`) and `flags` video+audio. hlsdemux2 holds the first frame some 18 s when the master playlist has a subtitle rendition, whatever streams are selected; with the subtitle renditions removed from the playlist (and its addresses made absolute) SVT1 starts in about 1.5 s. The player from commit 776ceb4 does all of this; `mirrordash_core/features/video/play.py` is its descendant, run by the core (a module's sandbox can't open the decoder, ARCHITECTURE #34), with an audio output and a volume, the soft-volume flag, a status line every 2 s and a 720p cap.

## Step 0 for the TV module (2026-11-13)

Behind ARCHITECTURE #34 (the core runs the player). Pi 3B, OS v0.16.0-os2, GStreamer 1.26.2, labwc 0.20.2, screen 1920x1080@60, the normal mirror page running; % of one core. gst = the player process, screen = the screen unit, labwc = the compositor, which **the earlier own-window totals above left out: it costs 15-18 % in every windowed run** (7 % fullscreen). "Held" = the page held still by `video_is_playing` (#33), "live" = the normal page. Gaps = clusters of 2 or more late frames after the first 3 s.

* **SVT1 live with sound** in a 960x540 card, 60 s, `playbin3` with `hlsdemux2` and the filtered playlist (the source picked 960x540 p50 each time):

| variant | page | gst | screen | labwc | gst+screen+labwc | dropped in 60 s | gaps per 10 s | first frame |
|---|---|---|---|---|---|---|---|---|
| jack, 3 runs | held | 43.5-46.2 | 0.4 | 17.5-18.1 | 61.5-64.7 | 3-12 | 0.18-0.54 | 1.2-1.4 s |
| jack, volume 0.05 | held | 46.9 | 0.5 | 17.4 | 64.8 | 8 | 0.36 | 1.24 s |
| HDMI | held | 45.7 | 0.2 | 17.2 | 63.0 | 3 | 0.18 | 1.16 s |
| HDMI, volume 0 (audio chain kept) | held | 46.5 | 0.2 | 17.3 | 64.0 | 8 | 0.18 | 1.18 s |
| jack, volume 0 (audio chain kept) | held | 45.7 | 0.5 | 17.7 | 63.9 | 10 | 0.54 | 1.37 s |
| jack | live | 48.8 | 8.7 | 18.0 | 75.5 | 128 | 0.89, each a half-second freeze | 1.22 s |

  Jack, HDMI and volume 0 cost the same (the chain stays: no saving, no harm). The hold is needed for SVT1 too. Soft-volume: playbin3 without flag 0x10 logs "No volume control found" and plays at full volume whatever `volume` says (the first five runs here did, at the jack mixer's 95 %). The jack's real output delay and lip sync were not measured.
* **Sizes**, a 720p50 clip without sound, 30 s, held: 480x270, 640x360, 854x480 and 960x540 gave gst 14-16 %, labwc 15-17 %, 0 gaps in 7 runs, 1-3 drops: the size makes no measurable difference, and labwc recomposites the whole 1080p output whatever the window's size. 1280x720 held (earlier report): 0.37 gaps per 10 s. Live page: 0.7-1.1 gaps per 10 s at every size up to 960x540, 1.5-3.3 at 1280x720.
* **A moved rule** (one run): `SIGHUP` to labwc did not move or resize a window that was already mapped; a restarted player landed on the new rule. Restart break, SIGTERM to the first frame, 3 runs each: a clip 1.0-1.1 s, SVT1 1.7-2.0 s (of which 0.7-0.9 s is Python's start).
* **Fullscreen and the modules**, SVT1 fullscreen with the page held, 63 s, one run per condition: player 31.9 %, labwc 7.0 %, 0 drops of 3220, first frame 1.57 s. The page's web process fell from 5.5 % to 0.1 % and the screen process from 2.0 % to 0.1 %. All six module instances together took 0.1-0.2 % of one core with or without video (the core 1.8-2.3 %, Matter 1.4-2.7 %): stopping the modules while a video plays fullscreen would save nothing worth any code.
* **GStreamer plugins on the image:** `subtitleoverlay`, `subparse`, `overlaycomposition`, `hlsdemux2` and `alsasink` are there; `textoverlay`, `pango`, `webvttdec` and `webvttparse` are not, so subtitles drawn into a video need a plugin in the image. `waylandsink` has no position, size or overlay property.
* **Not measured:** audible sync on the jack, a 10-30 minute run, temperature and `cma_alloc_fail` with the real stream, and the core-run player's own start time (the figures above are the kit's player).

## The module sandbox

Behind ARCHITECTURE #41 (every module instance a process and a user of its own): what was checked under the real unit and on the test mirror.

* **Under the real unit** (`scripts/sandbox-check`, 2026-10-25 and, with a folder per module, 2026-10-26): uids 70100 and 70101 with all capability sets 0 and `setuid(0)` refused, neither reading the other's data, listing the host's folder, writing the site or `uids.json`, or seeing the forkserver's `/proc`; the self-check 0 of 46 open; a module leaking memory killed by the kernel alone, three times, then paused, the others in the same processes and the unit active; uv installing as the site user. Again with a folder per module (2026-10-26): `six` installed as 70003 into a folder of its own, the links the unit's user's, an instance unable to write its own module's code, and a build backend made to attack (`scripts/sandbox-check/evil`, as 70004) refused writing another module's code, a `.pth` into its folder, a link in either site and a folder in `pkgs`; what an older shared site left (70000's) taken back and removed at the next change; the self-check 0 of 49 open.
* **On the Pi 3B** (v0.9.3-os2): the nine instances as 70100–70108 with no capabilities, the self-check 43 of 43 closed (another module's data included: the control process tells the self-check's user the folders it can't list), both Home Assistant instances reaching 192.168.1.85 through their own nftables rules, and a module taking 400 MB killed by the kernel alone (`CONSTRAINT_MEMCG`, its uid, `oom_score_adj` 500) three times, then paused and named on the Dashboard, the other eleven processes untouched.

## A systemd unit per instance

Behind ARCHITECTURE #41's choice of a forkserver over a unit per instance.

* Measured 2026-10-27 (x86-64, six instances each doing a module's work: a Jinja render, JSON, logging, an asyncio loop): a fresh Python per instance, as `mirrordash-module@.service` with `DynamicUser=` would start, has 32 MB of memory of its own (Private_Dirty, not RSS: libpython's shared pages aside), a fork of the forkserver 4 MB (9 MB on the Pi with real modules, above). So the 34 MB measured on the Pi 3B before was the process's own memory, not shared pages counted twice. Of the 32 MB, fastapi (for a module's routes) is 16 MB; an instance with only the loader, Jinja and httpx would still have 21 MB of its own, and take 1.2–1.5 s to start (here; about 4 s on a Pi 3B). For the test mirror's nine instances that is 100 to 250 MB more than now, against a 278 MB limit on a Pi 3B and 154 MB on a Pi 3 A+: still not an option. What it would buy is systemd doing the uid change (no `capset` of our own) and a memory limit per instance; the users per instance the forkserver already gives, and a limit per instance stays the open gap (Limits).

## Saving a module's settings

Behind ARCHITECTURE #41 (a changed setting restarts that instance alone, the others' cards sent again).

* On the Pi 3B test mirror (2026-12-16, app 0.21.5, 12 instances), a WebSocket client on the mirror logging when each card arrived and the admin's toggle on the weather instance (the same restart as a save): the page was back 1.7–3.3 s after a save, but every card came 12.6 s after it, as `_sync` sends them again at its end. Of that, about 7 s was reading the installed modules' schemas (0.5 s a time, mostly `Path.resolve` in `module_file` and the installed titles, asked about 15 times a sync) and 5 s waiting for `homeassistant.local`, which didn't resolve on the mirror. Tried on the mirror with switches: schemas once took it to 6 s; with no wait for the lookup the sync ended after 1.3 s and the restarted card was drawn after 2.3–2.9 s; keeping the screen's card cache over the reload gained nothing more (the cards came before the page was back); no page reload at all drew the card after about 2.3 s, half a second to a second sooner. Built: schemas once per reload, and a save looks up only names never tried. With it the cards came 1.4–3.1 s after a save and the restarted weather card was drawn after 3.2–4.9 s. When WebKit painted them wasn't measured (no camera on the screen).

## Module host memory

Behind ARCHITECTURE #41's Limits.

* Memory, measured on the Pi 3B test mirror with its nine instances (v0.9.3-os2, each process's `smaps_rollup` in a copy of the host run as pi): 167 MB of anonymous memory in the unit, against about 75 MB in one process. Of the 92 MB more: about 50 MB is each process's own copy of the forkserver's pages it touches (an instance with no module dirties 4.7 MB, all of it pymalloc's arenas and the heap it inherited, none in new mappings: reference counts are written whenever a shared object is used, which `gc.freeze()` doesn't stop; ten processes with the control process); about 10 MB the second clock and Home Assistant instance loading their package again; 9 MB `babel` loaded by both calendar and weather (9.3 MB a process); the rest other imports each process makes of its own. Preloading the standard library's modules every instance imports, `gc.disable()` in the instances and `MALLOC_ARENA_MAX=2` each changed the total by less than the run-to-run spread (about 9 MB). Within the 278 MB `MemoryMax` of a Pi 3B; on a 512 MB Pi 3 A+ (30 %: 154 MB) about five instances fit. A process per module package instead of per instance would be the way down (about 20 MB here, measured; ARCHITECTURE #41 Limits). Preloading `babel` (now the core's, for the language list) in the forkserver, its import and the mirror's language before the instances fork, made it 3 MB worse, not 9 MB better (three runs each on the Pi 3B, 156 against 159 MB): a forked instance alone had 0.5 MB of babel of its own instead of 7.8, but most likely every instance copies pages of the larger heap it inherits (not measured); the 50 MB of copied pages has no supported fix (making the forkserver's objects immortal is CPython's internals).

## An endless scroll

Behind ARCHITECTURE #37 (the mirror stands still between updates).

* Measured on a Pi 3B at 1080p (2026-10-23), with Cog on WebKit 2.48 and the news module: its endless scroll (`linear infinite`, under a `mask-image` fade) made WebKit draw 60 frames a second all day. The compositor thread took 17 % of a core, labwc 13 %, Cog 6 %, a kernel thread waited on page flips (load about 1.6 on an idle CPU), the CPU stayed at full clock and the Pi sat at 66 °C; with the scroll stepping instead, 54 °C.
* A smooth scroll with `steps(N)`, one whole pixel per step, no mask (the fades as still gradients on top) and `will-change: transform` drew only when it had moved a pixel: 28 flips a second at 28 px/s, about a quarter of the cost (WebKit 7 %, labwc 2 %, Cog 3 %), but never free. A still page draws nothing.
* With the screen off the output is disabled (`wlr-randr --off`): labwc asks for no frames and WebKit drew nothing even under the endless scroll (0 % and 0 flips), and a module's own timers cost nothing measurable.

## The screen's engine

Behind ARCHITECTURE #56.

* Memory and CPU on a Pi 3B with the same modules, the screen on, 10 minutes after start (2026-11-06): Cog on WebKit 2.48 211 MB (PSS of the screen's processes), about 10 % of a core, 13 MB CMA free; the launcher on WPE 2.54 193 MB, about 8.6 %, 35 MB CMA free. The page looks the same.
* WebKitGTK on the Pi 3 (GTK 4.18 gets no EGL on the vc4 and draws on the CPU): 226 MB and about 20 % of a core, against Cog's 101 MB and about 8 % in that test.
* A change of site while the screen is off aborted WPE 2.54.0 to 2.54.2 (`RELEASE_ASSERT(!priv->frameCallback)` in `WPEViewWayland.cpp`): `loading.html` from `file://` going on to `localhost` was such a change, 12 aborts in 12 starts with the screen turned off while loading (WPE 2.54.0-2, 2026-11-06). Cog 2.48 crashed about once a second for as long as the screen was off.
* Fixed in 2.54.3 (WebKit 326491@main). Measured on the Pi 3B on 2026-12-18 (WPE 2.54.5-1~mirrordash3, MiniBrowser): a `file://` page going on to `http://localhost:8000/` after 4 s, the output turned off 3 s after the start: 12 of 12 runs changed site (a new WPEWebProcess each time), 0 aborted.
* The screen off by `wlopm --off` instead of `wlr-randr --off` aborted WPE just the same, and freed about 5 MB of CMA where `wlr-randr` frees 10.
* **Fonts that pile up** (Pi 3B, WPE 2.54.5-1~mirrordash3, 2026-12-22): the web process held 565 MB (memory and swap) after 4 days, most of it copies of the unpacked variable Inter (882 kB each, about 500 by a sample of its heap). With the screen on it stood still at 27 copies for 8 minutes of cards being drawn again; each `wlr-randr --off` and `--on` added about 55 (27, 78, 137, 197), about 60 MB. Three times off and on with other choices, copies before and after: one plain file per weight 7 and 7 (2 MB), DPMS instead of `wlr-randr` 21 and 21, the variable font with `font-optical-sizing: none` 25 and 169.
* **Why the fonts pile up**: WebKit keeps at most 8 variations of a web font (WebKit bug 319590) and makes the rest again each time the page resolves its fonts, while the old copies wait in its font cache. WPE 2.54.5 made each size a variation of its own (`opsz`, bug 256457). In a Debian sid container (2026-12-22, a plain page with 25 sizes and weights, the output off and on 5 times): 2.54.4 6 copies all the time, 2.54.5 27 to 331. On 2.54.4 7 weights stay level and 8 grow. It falls back at about 730 copies, more than a Pi 3 has room for. The WPE nightly 331297@main does the same; reported as [WebKit bug 337264](https://bugs.webkit.org/show_bug.cgi?id=337264).

## The stress test

`scripts/stress_mirror.py` on a Pi 3B, app 0.25.1, WPE 2.54.5, 2026-12-22: the screen off and on, memory of the screen's processes (anonymous memory and swap).

| | Memory after each time, from the third | Verdict |
|---|---|---|
| Inter as plain files (0.25.1) | 137 138 139 140 141 134 135 130 MB | level |
| The variable font put back | 253 298 236 297 263 322 MB | up 63 MB, twice the level |

- With the leak the memory jumps up and down once it is short, since WebKit frees some of it. The lowest values didn't rise steadily and a first version of the test passed it; the median slope finds it.
- **One open file more each time the screen goes off and on**, also in 0.25.1: `mirrordash-screen` keeps another `/dev/dri/card0` (16 to 25 in 8 times). Its limit is 1024.
  The cause is in WebKit, also in its main branch on 2026-12-22: labwc gives the output a new id each time it comes back, WebKit makes a `DisplayLink` for every id and never removes one (`DisplayLinkCollection`, "FIXME: Remove unused display links?"), and each holds the display open for its vblank. Six times off and on: 1 to 7 as it is, 0 to 0 with `WEBKIT_FORCE_VBLANK_TIMER=1`, which skips that code.
  What happens at the limit, simulated on the same Pi: with the limit lowered to what the process had open (`prlimit`), it went on through 7 times off and on. It opened no more `card0`, the page loaded again when asked, and it drew as before (590 messages to labwc in 5 s, 592 before). With the limit at 65536 and 1100 more `card0` opened (`gdb`) it drew as before too (574). Not tried: video at the limit.

## The measuring over days

The first long run of *Measure this mirror* (`features/measure`), Pi 3B, app 0.26.0, OS 0.26.0-os1, 2026-12-28 to 2027-01-02, 107 hours without a restart.

- **The core grew from 66 to 87 MB, by being measured**: 15.8 of the 21.1 MB came in the sample right after the hourly look, which read the whole growing file inside the core. Everything else added 1.6 MB in the last 80 hours.
- **Kept memory, not a leak** (the mirror's file played back on x86-64, Python 3.14.5, growth over 106 looks): a growing file 5 MB and still rising, a file of one size level at 5 to 8 MB, no look 0.1 MB, the look in a process of its own 0.7 MB. That look takes 1.0 s on the Pi with 1321 samples.
- **The screen's web process** ended at 155 to 165 MB. Between two of WebKit's clean-ups it rises 0.2 to 0.8 MB an hour with the screen off. The level after a clean-up was 140 to 143 MB on December 30, 148 to 154 after five page reloads on December 31 and 154 to 155 the two days after. Page reloads raise it, see below.

## Page reloads and the screen's memory

2027-01-02, WPE 2.54.6. Every saved setting reloads the mirror's page.

- **On the Pi 3B** (0.26.0-os1) 16 reloads took the screen from 152 to 177 MB, about 1.5 MB each. Eight minutes' rest and two screen wakes gave nothing back.
- **The same on x86-64**, in a container with the same WPE version and the mirror's recorded cards, 90 reloads one second apart, growth per reload from 30 to 90: 1.3 to 1.5 MB, still rising. Without the cards' scripts 0.0 to 0.3 MB, and with scripts that do nothing none.
- **The cause is WebKit's cache for `querySelectorAll`** with a plain tag or class selector (`'.clock-hm'`, `'div'`, `'*'`). The document keeps the results, the results hold the elements and the elements keep the document, so the old page is never freed. A lone `root.querySelectorAll('div').length` in a card's script gives the whole leak; the same elements found with `:not(script):not(style)`, which is not cached, give none. Of our modules only the clock does this.
- **WebKit has fixed it in its main branch** (bug 327220, commit 9e56c49291, 2026-10-13: `removedLastRef()` empties the cache). 2.54.6 doesn't have it.
- **Two ways round it, tried in the container only**: the clock asking with `':scope ' + selector` (199 MB after 90 reloads, 314 to 337 as it is), or the page removing every element in the cards' shadow roots on `pagehide` (233 to 254 MB, 0.1 to 0.2 MB per reload, for any module).
- Ruled out: fonts, timers, the WebSocket, the observers, the Content-Security-Policy and JavaScript garbage not yet collected.

## MQTT against a broker

Behind ARCHITECTURE #42.

* Another client on the broker (2026-10-27, Mosquitto 2.1.2 in Docker, the mirror as aiomqtt 2.5.1 over MQTT 5, another logged-in user as Zigbee2MQTT): MQTT says nothing about who sent a message, so on a broker with logins and no ACL any logged-in client could send the mirror a command, throw it off the broker by connecting with its client ID, and the mirror could write to any device's topics. A retained command was delivered again at every reconnect. With an ACL (the mirror writes `mirrordash/<id>/#` and its discovery, reads only its `…/set` topics; other clients only their own) and `use_username_as_clientid true` all of that was refused. What stayed: a client that must write discovery (Zigbee2MQTT, `homeassistant/+/+/+/config`) can add a made-up entity that claims the mirror's device; it can't make the mirror do anything.
* The mirror's `MaximumPacketSize` (64 kB) had the broker drop a 1 MB command, and `retainHandling=2` on the subscription kept the retained one away.
* Home Assistant's own Mosquitto add-on (2026-11-01, add-on 7.1.3 with Mosquitto 2.1.2, a real mirror) doesn't apply the ACL to its logins: with its documented `customize` setup the mirror's user still read discovery it may only write and wrote outside its topics, as the add-on's auth plugin answers the ACL check before Mosquitto's own. `use_username_as_clientid` in that folder opens a second listener on 1883, so the broker doesn't start.
* paho reads whatever packet comes, up to 256 MB, whatever `MaximumPacketSize` the mirror asked for: a fake broker sending 200 MB took the client to 230 MB. Ending the connection at a packet over 64 kB before reading it held it to 32 MB.
* The client's own memory: aiomqtt and paho-mqtt together about 750 kB and 1.5 MB of the core's memory beside what it imports already.
* Home Assistant's discovery has 32 platforms (home-assistant.io, 2026-10-27), with no `media_player`.

## The core's structure

Behind ARCHITECTURE #27 and #59.

* The split into features (#27), before and after: no function above grade C (from one F, three E and five D), average complexity A (4.3, from B 5.6), the largest Python file 513 lines (from 592), `admin.html` 245 lines (from 1763), routes 96 to 74.
* The imports between features (#59, 2026-11-11): 14 of the 16 features and `system_settings.py` were one knot of 57 imports between features, 15 pairs importing each other, kept from failing at import time by about 105 imports inside functions. After: 40 imports between features, one pair, 84 imports inside functions, and no cycle among the imports at the top of a file.

## The storage and boot partitions

Behind ARCHITECTURE #12 and #58 (2026-11-08 to 11; the scripts are in `scripts/storage-check/`).

- **The built OS image in an emulated Raspberry Pi 3B** (QEMU 10's `raspi3b`, the image's own kernel, initramfs and device tree; on the side of a running mirror, so not in CI). Each start was cut off by killing the emulator, a power cut; between starts p7 was changed from outside through a loop device. With the image from 472932a: after a first start, backups planted and the first two superblocks zeroed, `e2fsck -y` took group 3's copy with stale group descriptors, cleared 121,200 inodes and left errors; p7 mounted and refused every write, hydrate stopped and the app never started. That image's fix, hydrate from cc14751 run on a copy of that very partition (real e2fsprogs 1.47.2), rescued both backups before `-y`, rebuilt it and put them back bit for bit, pi's and 0600, with the bell's mark; `e2fsck -fn` clean after. The image from cc14751, start after start:

  | Start | p7 before it | What happened |
  |---|---|---|
  | 1 | a new card | `repart` made p6 and p7, hydrate set up `/storage`, the app started (391 s emulated) |
  | 2 | backups planted, the first two superblocks zeroed | repaired: both backups bit for bit, a planted file kept, `storage-repair` log |
  | 3 | new backups, five superblocks zeroed (only group 9's copy left) | repaired the same way; the bell told `storage-repair` |
  | 4 | every superblock copy zeroed | made anew (a new UUID), started as a new mirror (venv from `base_venv`), `storage-rebuilt` log and its red notice on the bell's first look |

  Every partition `e2fsck -fn` clean after (a plain `-n` right after a kill reports 4 until the journal is replayed, as after any power cut). To do it again: give the device tree what the Pi firmware and `dtoverlay=disable-bt` would (`fdtput`: `/chosen/bootloader` `partition` 2 and `tryboot` 0, no `bluetooth` under the PL011 so `ttyAMA0` is a console, `status = "disabled"` on `watchdog@7e100000`, whose power-domain writes QEMU's model takes for a reset), grow the image to 8 GiB (QEMU's SD card is a power of two), and append `console=ttyAMA0,115200 systemd.journald.forward_to_console=1` to the image's `cmdline.txt`; a start to the app takes about 7 minutes.
- **`scripts/storage-check`, in CI on every push.** `check.sh`, the real hydrate and storage-rescue on a loop device with real e2fsprogs and mount: a partition just not mounted and one with its first superblock zeroed are repaired and never formatted; one e2fsck gives up on is made anew with the newest automatic and hand-made backup back bit for bit, pi's and 0600, a `storage-rebuilt` log and the bell's mark; one `-y` leaves mountable but refusing writes has its backups in RAM before `-y` runs and is made anew; one e2fsck fixed but that doesn't mount stops untouched; `mkfs.ext4 -F` refuses one in use. `boot-writes.sh`, dm-log-writes: every state a cut can leave while `cmdline.txt` or `config.txt` is written, a cut inside each multi-sector write included, read as the firmware reads it and after `fsck.fat -a`: 0 of 6 and 0 of 10 broken as the image ships; the replaced file's known broken state is found (1 of 15, 1 of 19; it must be, or the check is blind).
- **Under Debian's systemd in a container.** With `nofail` and a device slow to appear, hydrate started 3.6 s before `storage.mount` ended without `After=storage.mount`, right after it with. `systemd-fsck` on a FAT left dirty ran `fsck.fat -a` and left it clean.
- **Unit tests:** `tests/test_hydrate.py` (a partition e2fsck gave up on is made anew with its backups and a `storage-rebuilt` log; one it fixed never is; `storage-rescue` on an ext4 image with its first superblock zeroed), `tests/test_api_backup.py` (weekly, unchanged, pruned, secrets, no download, restore), `tests/test_notifications.py` (told on the first look of the start that rebuilt it only), `tests/test_audit_image.py` (cmdline.txt written in place, never without `root=`), `tests/test_gpio_helper.py` (the block keeps its size, config.txt written in place), `tests/test_ab_updates.py` (the new slot keeps or pads its block), `tests/test_visual_admin.py` (the row in Chromium).
- **Not checked:** a physical Pi with a real SD card (a real power cut, a card that loses blocks, the firmware's own FAT reading). The fixed image's rescue before `-y` followed by a rebuild in a whole emulated start: with the same damage `-y` repaired the partition both times, as how a superblock copy's descriptors have gone stale depends on the partition's past, so that path is shown on the one partition that produced it (offline) and in `check.sh`, not in a start.

## HDMI-CEC

Behind ARCHITECTURE #55 (2026-11-06, a Pi 3B).

- **The adapter with the output off.** The CEC adapter keeps its address and sends with the HDMI output off, by `wlr-randr --off` and by `wlopm --off` alike.
- **A monitor without CEC.** The monitor there (Samsung S24D300) has no CEC, so the poll of the TV goes unanswered and a screen change waits 0.7 s for it; nothing else is sent.
- **Not checked:** a TV. The active-source and power-status answers are parsed as cec-ctl prints them, not as seen from one.
