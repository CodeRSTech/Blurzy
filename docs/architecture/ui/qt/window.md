# Main window

Source: `src/app/ui/qt/window`

`Window` builds the main Qt window, places the preview, side panels, transport
controls, and data panel, and exposes UI events to the controller/handlers.
Close handling coordinates the UI shutdown path; session and worker cleanup
are performed through Application/session lifecycle operations rather than by
individual child widgets.

The welcome card offers videos, projects, recent files and missing-media
recovery. The window routes local video drops or a single `.blurzy` file to
the same handlers as the File menu. The controller checks for modified
projects every 500 ms; destructive actions check again immediately. Application
appearance follows the persisted default theme from Settings, which supports
System, Light, and Dark modes.

See [Qt sections](sections.md), [preview widgets](widgets.md), and
[UI handlers](../handlers.md) for the components the window composes.
