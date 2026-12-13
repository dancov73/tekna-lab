# Tekna Lab — quick guide

Tekna Lab measures athletics movements from video: you mark the moments and the points of the body, the program gives you
times, angles, distances and speeds. This guide covers the first hour. The complete manual is in Italian
(`tekna-lab-manuale.md`).

This is a test version. If a number looks wrong, trust your eyes and tell us.

To change the language use **Lingua · Language**, at the bottom right of the first page. With a session open it is in the
≡ menu, and it takes effect the next time you open the program. F1 opens this guide.

## Install

- **Windows** 10 or 11: double-click the file ending in `Windows.exe`. Windows warns that it does not know the program,
  because the installer is not signed: choose **More info**, then **Run anyway**. No administrator password is needed.
- **Linux** (Ubuntu 22.04, Mint 21, Debian 12 or later): double-click the file ending in `Linux.deb`.

Everything is included, except the network that finds the body points and the muscle model: the program downloads them
when you ask for them. A new version installs over the old one and does not touch your sessions.

## Before you film

- Put the camera on a tripod, side-on to the running direction, as far away as the zone you want to see allows. Do not
  pan, do not zoom, turn stabilization off.
- Use at least 120 frames per second, better 240, with good light. One frame at 240 fps is 4 ms: no contact time can be
  more precise than that.
- To get meters, you need references whose position you know. The simplest are two poles on the running line, a few meters
  apart, each with marks at 0, 1 and 2 m.
- On the first page, **Prepare the shot…** draws the track from above and tells you where to put camera and poles.

## The six steps

The steps are at the top of the window. You can open any of them at any time.

**1 Trial.** On the first page choose the kind of analysis, then **Open video…**. The kind decides which events and
measures the program suggests; you can change it later. Here you also choose the athlete and their mass, which is needed
for forces.

**2 Scene.** This is where pixels become meters. In the **Camera and planes** tab choose **running plane**, write the x and
y of a reference in meters, press **+ Place on video** and click it on the video. Four references are enough; with six, or
four and one check point, the program also tells you how large the error is. Press G to see the check grid: it must lie on
the references. Without this step you still get times and angles in the image, not meters.
**Save…** keeps the scene and **Load ▾** takes it from the library or from another session, so the next trial filmed from
the same place takes a moment.

**3 Sync.** Only for more than one camera, for sensors and for timing gates. With one video, skip it.

**4 Mark.** In the **Events** tab go to the frame and press Enter: the program marks the next event of the list, for example
*touchdown R* or *toe-off R*. In the **Points** tab choose a point and click it on the video, or press **Detect** to let a
network find the body points in the whole video. The first time it asks before downloading its files. The video never leaves
your computer.

**5 Analyze.** Measures, drawings, comparison of two trials, forces, vectors, muscles, stopwatches.

**6 Present.** Images with the drawings, tables in CSV, and video, also in slow motion and edited in several clips.

## Correcting

- Click a point to choose it, drag it to move it, Del to remove it from that frame. Shift+click marks a hidden point: it
  counts as estimated.
- Your clicks always win: neither the network nor the skeleton ever changes them.
- Stretches the network is not sure about are listed as *to check*, in yellow.
- Ctrl+Z undoes, Ctrl+Shift+Z redoes.

## Moving around

| Keys or mouse | What it does |
|---|---|
| ← → or the wheel | one frame |
| Shift+← Shift+→ | ten frames |
| Ctrl+← Ctrl+→ | previous or next mark on the timeline |
| Space | play, pause |
| Ctrl+wheel, or two fingers on the trackpad | zoom |
| Space held down, or right button, and drag | move the zoomed image |
| 0 | whole image |
| 1 … 9, O | show or hide what is drawn on the video; O hides everything |
| F2 … F6, F10 | open or close the parts of the window; F10 only the video |
| M | mark a key moment in this frame |
| Ctrl+S | save the session |

## How far to trust a number

Every number says where it comes from: *measured by hand*, *measured automatically*, *entered* or *inferred*. Where a point
is missing, the measure is missing too: the program does not fill the gap.

- **Times** depend on the frame rate. A contact time from a 240 fps video can be off by one frame at each end.
- **Angles** are angles in the image. They are right when the movement is side-on to the camera.
- **Distances and speeds** are right on the running plane, not in front of it or behind it.
- **Muscles and forces** are estimates from a model, not measurements.

## What stays in Italian

Tables exported in CSV and the complete manual. The names you write (athletes, sessions, scenes) stay as you write them. A
session saved in English opens in Italian, and the other way round.

## Files and privacy

A session is a file ending in `.tva.json`; it does not contain the video, so keep them in the same folder. Videos, sessions
and exported images show athletes, who are often minors: treat them as personal data.

If something goes wrong, a window tells you where the error log is; **About** also opens its folder, and **Copy the details**
takes the version and the kind of computer to paste into your message. Please send us the log file and what you were doing;
look at it first, because it can contain the names of your folders and files.
