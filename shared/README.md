# shared

Code that both the analysis program and the setup tool use.

| Module | Content |
| --- | --- |
| `geometry.py` | The foot point of a tracked box and point containment in a polygon. |
| `config.py` | Reads and validates the store code, entrance line, aisle areas, and visit-gap tolerance. |
| `config_writer.py` | Saves the entrance and aisle drawings to the edge TOML file. |

Coordinates are pixels of the original video frame. The setup tool and analysis share the same geometry validation. The analysis pipeline reads the `[detector]` and `[tracker]` tables.
