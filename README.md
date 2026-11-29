<div align="center">

# SmartScreen AI

**Real-time audience-targeted advertising for digital screens**

A camera sees who is standing in front of the screen — women, men or children —
and the system picks the next ad for that audience. Built as a demo for airports and other transport hubs.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-YuNet-5C3EE8?logo=opencv&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-MiVOLO-EE4C2C?logo=pytorch&logoColor=white)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-FairFace-005CED?logo=onnx&logoColor=white)
![Privacy](https://img.shields.io/badge/faces-never_stored-2ea44f)

<!-- Add a screenshot of the control panel: save it as docs/screenshot.png -->
<img src="docs/screenshot.png" alt="Control panel" width="900">

</div>

---

## Features

- **Live audience detection** — face detection, tracking and gender / age estimation in real time on a regular laptop CPU (no GPU needed)
- **Smart ad selection** — the next ad is chosen when the current one ends, based on everyone who watched it
- **Hybrid recognition** — a fast model labels everyone instantly, a stronger model (face + body) double-checks in the background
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
    D --> E[FairFace<br/>fast labels]
    D --> F[MiVOLO<br/>face + body check]
    E --> G[Votes per person]
    F --> G
    G --> H[Rules<br/>pick category]
    H --> I[Ad screen]
    G --> J[(SQLite<br/>anonymous stats)]
```

1. **Detection.** [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) finds faces and 5 landmarks (eyes, nose, mouth corners). Too small faces and faces turned to the side are skipped.
2. **Tracking.** Each face is matched to a known person by predicted position (with speed), face size and clothing colors, so one person = one visitor.
3. **Recognition.** In `hybrid` mode FairFace labels every face several times per second. [MiVOLO](https://github.com/WildChlamydia/MiVOLO) (a transformer that looks at the face *and* the body) re-checks people in a background thread, new people first. Its answer has priority. A person is counted only after MiVOLO has confirmed them.
4. **Decision.** When an ad ends, everyone seen during it is weighted (new viewer 1.0, already served 0.3, left early ×0.5), and the rules choose the next category:

| Situation | Result |
|---|---|
| More than half are children | Kids ad (exactly half → 50/50) |
| One gender ≤ 55% of adults | General ad |
| One gender ≥ 70% of adults | Ad for that gender |
| Between 55% and 70% | Chance grows linearly |
| Any targeted choice | 30% chance of a general ad (never two general ads in a row) |

Inside a category the least-shown ad of the day plays next, never the same ad twice in a row.

## Recognition modes

Set `GENDER_MODEL` in `config.py`:

| Mode | Speed | Accuracy | Notes |
|---|---|---|---|
| `fairface` | fast | good on frontal faces | lightweight, no extra install |
| `mivolo` | slow | best | uses face + body |
| `hybrid` | fast | best | **recommended**: FairFace instantly, MiVOLO corrects |

## Quick start

Requirements: Windows / Linux / macOS, Python 3.12, a webcam or a video with people.

```bash
git clone https://github.com/<your-username>/<repo-name>.git
cd <repo-name>
python -m venv venv
venv\Scripts\activate            # Linux / macOS: source venv/bin/activate
pip install -r requirements.txt
pip install -r requirements_mivolo.txt   # for "mivolo" and "hybrid" modes (~1 GB)
python server.py
```

Models download automatically on the first run (`models/` and the Hugging Face cache).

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
mivolo_model.py    MiVOLO v2 age / gender from face + body (PyTorch)
genderage.py       optional InsightFace model
rules.py           which category to show
video_source.py    webcam / file / RTSP with low latency
db.py              anonymous statistics (SQLite)
config.py          all settings in one place
static/            web interface (HTML, CSS, JS, Chart.js)
mivolo/            MiVOLO model code (Apache-2.0)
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
| [MiVOLO v2](https://huggingface.co/iitolstykh/mivolo_v2) | age / gender (face + body) | code Apache-2.0; check the weights' terms before commercial use |
| [InsightFace genderage](https://github.com/deepinsight/insightface) | optional, off by default | non-commercial only |
| [Chart.js](https://www.chartjs.org/), [Inter](https://rsms.me/inter/) | charts, font | MIT, OFL |

## Roadmap

- New presentation-ready design
- Run on a mini PC next to the screen instead of a laptop
- Several screens and cameras from one panel
- Export of analytics reports for advertisers

---

<div align="center">
Built at the SDU Technopark · 2026
</div>
