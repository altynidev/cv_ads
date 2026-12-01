<div align="center">

# SmartScreen AI

**Real-time audience-targeted advertising for digital screens**

A camera sees who is standing in front of the screen — women, men or children —
and the system picks the next ad for that audience. Built as a demo for airports and other transport hubs.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-YuNet-5C3EE8?logo=opencv&logoColor=white)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-FairFace-005CED?logo=onnx&logoColor=white)
![Privacy](https://img.shields.io/badge/faces-never_stored-2ea44f)

<!-- Add a screenshot of the control panel: save it as docs/screenshot.png -->
<img src="docs/screenshot.png" alt="Control panel" width="900">

</div>

---

## Features

- **Live audience detection** — face detection, tracking and gender / age estimation in real time on a regular laptop CPU (no GPU needed)
- **Smart ad selection** — the next ad is chosen when the current one ends, based on everyone who watched it
- **Smooth tracking** — each person keeps one face box that glides after them, with motion prediction and smoothing
- **Calibrated gender estimation** — the model's bias toward "man" is corrected and measured on 939 labeled faces
- **Three web pages** — control panel, full-screen ad screen, analytics dashboard
- **Any video source** — webcam, video file or IP camera (RTSP), switchable on the fly
- **Manual override** — play any ad with one click
- **Analytics** — impressions, visitors, audience by gender and age, dwell time, charts over time
- **Privacy by design** — faces are processed in memory and never saved; only anonymous counters go to the database
- **RU / EN interface**

## How it works

```mermaid
flowchart LR
    A[Camera / video / RTSP] --> B[YuNet<br/>face detection]
    B --> C[Filters<br/>size, head turn]
    C --> D[Tracker<br/>who is who]
    D --> E[FairFace<br/>gender + age]
    E --> K[Calibration<br/>bias correction]
    K --> G[Votes per person]
    G --> H[Rules<br/>pick category]
    H --> I[Ad screen]
    G --> J[(SQLite<br/>anonymous stats)]
```

1. **Detection.** [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) finds faces and 5 landmarks (eyes, nose, mouth corners). Too small faces and faces turned to the side are skipped.
2. **Tracking.** Each face is matched to a known person by predicted position (with speed), face size and clothing colors, so one person = one visitor.
3. **Recognition.** [FairFace](https://github.com/joojs/fairface) (ResNet34) estimates gender and age for every face several times per second. Its gender score is calibrated (`GENDER_BIAS_SHIFT`), then averaged over the last 30 analyses of the same person. A person is counted after being seen for 1 s with at least 3 analyses.
4. **Decision.** When an ad ends, everyone seen during it is weighted (new viewer 1.0, already served 0.3, left early ×0.5), and the rules choose the next category:

| Situation | Result |
|---|---|
| More than half are children | Kids ad (exactly half → 50/50) |
| One gender ≤ 55% of adults | General ad |
| One gender ≥ 70% of adults | Ad for that gender |
| Between 55% and 70% | Chance grows linearly |
| Any targeted choice | 30% chance of a general ad (never two general ads in a row) |

Inside a category the least-shown ad of the day plays next, never the same ad twice in a row.

## Accuracy

Measured on **939 face crops** from test videos (airports and a street). Reference labels come from the MiVOLO v2 model (face + body), spot-checked by eye.

| Setting | All faces | Women | Men |
|---|---|---|---|
| FairFace, no calibration | 89.1% | 75.6% | 98.6% |
| FairFace, calibrated (`GENDER_BIAS_SHIFT = 1.0`) | 90.3% | 83.2% | 95.3% |

These are per-frame numbers. In the app each person is judged by the average of many frames. Faces smaller than 1.2% of the frame width or turned more than 45% to the side are skipped.

## Quick start

Requirements: Windows / Linux / macOS, Python 3.12, a webcam or a video with people.

```bash
git clone https://github.com/<your-username>/<repo-name>.git
cd <repo-name>
python -m venv venv
venv\Scripts\activate            # Linux / macOS: source venv/bin/activate
pip install -r requirements.txt
python server.py
```

Models download automatically on the first run into `models/`.

Put your ads into folders (file name = title on screen, `dior_sauvage.mp4` → "Dior Sauvage"):

```
videos/women/   videos/men/   videos/kids/   videos/general/
```

Open in a browser:

| Page | URL |
|---|---|
| Control panel | http://localhost:8000/control |
| Ad screen (open on the TV, press F11) | http://localhost:8000/screen |
| Analytics | http://localhost:8000/analytics |

Test videos with people go to `sources/` and appear in the source list. To check recognition quality on a video frame by frame:

```bash
python check_video.py sources/your_video.mp4
```

## Project structure

```
server.py          FastAPI server: pages, REST API, live events (SSE), camera stream
engine.py          main loop: frames, analysis threads, visitors, ad switching
face_detector.py   YuNet face detection
tracker.py         matching faces between frames (position, speed, size, clothing colors)
fairface.py        FairFace age / gender (ONNX)
genderage.py       optional InsightFace model
rules.py           which category to show
video_source.py    webcam / file / RTSP with low latency
db.py              anonymous statistics (SQLite)
config.py          all settings in one place
static/            web interface (HTML, CSS, JS, Chart.js)
```

## Privacy

- Faces are processed in memory and are never written to disk.
- The database stores only anonymous events: time, ad, category, counts, age group, dwell time.
- Optional face blur in the interface: `BLUR_FACES = True`.

## Models and licenses

| Component | Purpose | License |
|---|---|---|
| [YuNet](https://github.com/opencv/opencv_zoo) | face detection | MIT |
| [FairFace](https://github.com/joojs/fairface) | age / gender | CC BY 4.0 |
| [MiVOLO v2](https://huggingface.co/iitolstykh/mivolo_v2) | reference labels for the accuracy test only | code Apache-2.0 |
| [InsightFace genderage](https://github.com/deepinsight/insightface) | optional, off by default | non-commercial only |
| [Chart.js](https://www.chartjs.org/), [Inter](https://rsms.me/inter/) | charts, font | MIT, OFL |

## Roadmap

- New presentation-ready design
- Hybrid mode: FairFace for speed + MiVOLO (face + body) for accuracy
- Run on a mini PC next to the screen instead of a laptop
- Several screens and cameras from one panel
- Export of analytics reports for advertisers

---

<div align="center">
Built at the SDU Technopark · 2026
</div>
