# Getting started

## Requirements

- Python 3.12+.
- A compatible monitor.
- Compatible model providers and weights for the intended detection features. *Hardware support varies by provider.*

??? info "Running on Ubuntu"

    On Ubuntu, Qt also needs native libraries that are not bundled in its Python
    wheel. For headless tests, install:
    ```bash
    sudo apt-get update
    sudo apt-get install --no-install-recommends -y libegl1 libopengl0 libpulse0
    ```
    A desktop session may need additional platform-plugin libraries provided by
    your distribution. The offscreen setting used in CI is for tests, not normal
    interactive use.

## Running the app

### Clone the repository

```console
git clone https://github.com/CodeRSTech/Blurzy.git
cd Blurzy
```

### Create virtual environment

```console
python -m venv .venv
```

#### Activate the virtual env

`source .venv/bin/activate` *(Linux/macOS)* 

`.venv\Scripts\Activate.ps1` *(Windows)*.

### Install dependencies

```console
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### Run

```console
blurzy
```

The editable installation provides the `blurzy` GUI command. Runtime
dependencies are maintained in `pyproject.toml`; `requirements.txt` delegates
to that metadata.

## Open your first video

Choose **Open Videos** (`Ctrl+O`) or drag one or more local videos into the
window. To continue earlier work, choose **Open Project** (`Ctrl+Shift+O`)
or drop a single `.blurzy` file. Open JSON projects through the file dialog;
annotation JSON belongs in **Import / Export** instead.

<figure markdown="span">
  ![Welcome card with Open Videos and Open Project buttons and their keyboard shortcuts](assets/screenshots/welcome.webp)
  <figcaption>The editing controls appear once you open a video.</figcaption>
</figure>

Open **Edit → Settings...** to change persistent app preferences and defaults
for newly opened videos. The settings form scrolls on shorter displays, while
the dialog stays within the available screen area.

The **Default theme** preference offers **System**, **Light**, and **Dark** themes.
The sidebar groups Detection, Tracking, Preview, Render, and optional Privacy
Features into collapsible sections. Preview annotations use canvas-scaled
outlines and readable captions; table colors are swatches with exact values in
tooltips. Hover an annotation toolbar icon to see its action.

## Review and export

???+ example "Typical workflow"

    1. Open a video.
    2. Select an available YOLO, TorchVision, or MTCNN model, choose labels and
       confidence, then run **Detect All Frames** and wait for completion.
    3. Review detections in the editable detection layer, then choose Hungarian,
       ByteTrack, DeepSORT, or BoT-SORT and run tracking.
    4. Review and edit the resulting tracks in the editable tracking layer.
    5. Adjust Preview controls for editor overlays and Render controls for
       exported-video blur.
    6. Save the project when you want to preserve session state. Import or export
       detection/tracking layers as JSON or CSV when exchanging annotations.
    7. Choose **File → Export Video** (`Ctrl+E`) and review the result.

If stored detection results cover only part of the video, **Start Tracking**
warns before replacing existing tracking output. **Okay** cancels by default;
**Proceed Anyway** explicitly accepts potentially missing subjects. Tracking
cannot start while detection is running. Stored empty detection results count
as processed frames; imported/older data is not proof a full detection run
completed. Use JSON rather than CSV when exchanging layers with empty frames:
JSON keeps an explicit `[]`, while CSV has one row per box. If the chosen
source has no boxes at all, tracking stops before replacing existing tracks.

The **Detected objects** tab shows reviewed detections (B), while **Tracking
results** shows reviewed tracks (D). In the Tracking tab, the next/previous
occurrence deletion actions remove the selected tracks strictly after/before
the current frame, leaving that frame and original C output intact.

<figure markdown="span">
  [![Zoomed editor showing two synthetic targets, one selected track and the matching Tracking results row](assets/screenshots/crossing-tracks.webp)](assets/screenshots/crossing-tracks.webp)
  <figcaption>Two crossing targets from Blurzy-synthgen, tracked with Hungarian IoU. Here the table shows two tracks, but the status reads “Export blur: Off”.</figcaption>
</figure>

In crowded scenes, select a box to give its caption priority. Other captions
may move, shorten to an ID or disappear. The table still lists the boxes.

!!! warning "Preview masks follow tracking output, not the selected tab"

    Mask/live-blur preview and blurred-video export prefer populated D and
    otherwise use C for the video as a whole. They do not blur B just because
    Detected objects is active, and an empty D frame does not fall back to C
    for that frame. Outlines on the active tab can therefore differ from the
    regions being blurred. Check the mask count below the tables and turn on
    **Render → Enable Blur** before exporting. To see the effect in the editor,
    also turn on **Preview → Blur Preview**. The count is input boxes, not
    unique people or separate blurred regions.

???+ info

    Long-running operations use background workers and report progress in the UI.
    If a provider is unavailable, consult its installation guidance and verify its
    model weights and hardware requirements.

Appearance-aware tracking uses frame-derived 128-, 256-, or 512-dimensional
embeddings when a readable video path is available. Offline post-processing can
stitch compatible tracklets in both temporal directions and apply Gaussian
Smoothed Interpolation (GSI) across accepted gaps. Privacy Shield (Paranoid Mode)
adds conservative track-box sizing and temporal padding; it supplements, but
does not replace, review of the final result.

## Save and reopen a project

Use **Save Project** (`Ctrl+S`) to keep the open videos' paths, playheads,
settings and annotations together. **Save Project As** (`Ctrl+Shift+S`) creates
a separate project. Adding a video, editing boxes or changing processing
settings marks the project **Unsaved**. Seeking alone does not. New, Open and
Exit offer **Save**, **Discard** or **Cancel** when there are unsaved changes.

The welcome card shows the last three projects. **File → Open Recent** lists
up to five. **Clear Recent Projects** removes these shortcuts, not the files.

!!! tip "If a video has moved"

    Projects reference video files; they do not contain footage. A partial load
    keeps unavailable sessions and their saved annotations, even if you save
    again. Choose **File → Locate Missing Video**, select the missing entry if
    prompted, and point to the original footage. Blurzy checks that the saved
    frames fit, **not** that the content matches. Check the alignment, then
    save to keep the new path.