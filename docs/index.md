# Blurzy documentation

Blurzy is an under-development desktop application for detecting and tracking
subjects in video, reviewing annotations, and exporting video with selected
subjects blurred.

<figure markdown="span">
  [![Dark editor with blurred pedestrians, colored track outlines and the Tracking results table](assets/screenshots/street-review.webp)](assets/screenshots/street-review.webp)
  <figcaption>Reviewing a street scene from MOT17. The status below the tables shows 24 mask boxes from reviewed tracks and confirms that export blur is on. Select the image for the full-size editor.</figcaption>
</figure>

## What you can do

- Open videos, resume a recent project or [reconnect moved footage](getting-started.md#save-and-reopen-a-project).
- Run detection with supported model providers and track subjects.
- Review and edit bounding-box annotations.
- Import and export annotation data and export blurred video.
- Monitor long-running detection, tracking, and export tasks without blocking
  the desktop interface.

Model availability depends on the installed providers, model weights, and
hardware/runtime support. Blurzy does not yet claim a stable release or a
model-independent detection experience. Review annotations and exported video
before relying on the result; automated detection can miss subjects.

## Explore the project

- [Getting started](getting-started.md): install and launch the desktop app.
- [Development](development/development.md): run tests, build packages, and preview this site.
- [Architecture](architecture/overview.md): understand the Clean Architecture layers, four data layers, and processing workflows.
- [Engineering conventions](development/documentation-style.md): follow the
  project's documentation style.
- [Planning notes](planning/README.md): read proposals, not implemented features
  or a committed roadmap.

The current workflow includes detection with YOLO, TorchVision, or MTCNN
providers; Hungarian, ByteTrack, DeepSORT, and BoT-SORT tracking; editable
annotation layers; project save/load; JSON/CSV layer interchange; and separate
preview and rendered-video blur controls. Provider availability and hardware
requirements vary. Review annotations and exported video before relying on
automated redaction.

[Project homepage](https://CodeRSTech.github.io/Blurzy/) ·
[Source repository](https://github.com/CodeRSTech/Blurzy) ·
[Portfolio](https://www.rishbhsharma.in)
