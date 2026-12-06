# shared

Code that both the analysis program and the setup tool use.

| Module | Content |
| --- | --- |
| `geometry.py` | The foot point of a tracked box and point containment in a polygon. |
| `config.py` | `load_site_config(path)` reads the store code, entrance line, aisle areas, and visit-gap tolerance. |

Coordinates are pixels of the original video frame. The setup tool writes the shared configuration (ODK-62). The analysis pipeline reads the `[detector]` and `[tracker]` tables.
