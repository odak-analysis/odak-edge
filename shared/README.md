# shared

Code that both the analysis program and the setup tool use.

| Module | Content |
| --- | --- |
| `geometry.py` | `foot_point(box)`: the bottom centre of a person's box, where the person stands. |
| `config.py` | `load_site_config(path)`: the store code (`[store]`) and the entrance counting line (`[entrance]`) of the edge configuration. |

All coordinates are pixels of the original video frame. `config.py` only reads the file; writing it belongs to the setup tool (ODK-62), and aisle areas are added with the dwell measurement (ODK-52). The `[detector]` and `[tracker]` tables are read by the analysis program.
