# A step sequence (SFC) as JSON, the input of `scripts/sfc.py`

| Key | Content |
|---|---|
| `pou`, `type` | name; `program` or `functionBlock` |
| `vars` | the ST declaration: `VAR ... END_VAR` blocks only. The `PROGRAM` or `FUNCTION_BLOCK` line is added. No `AT` addresses |
| `steps` | every step once: `name`, `initial`, `entry` / `main` / `exit` (ST text), `actions` |
| `steps[].actions` | `name` (an entry of `actions` or a BOOL variable), `qualifier` (`N` if left out), `time` |
| `actions` | `name` and `st` |
| `body` | the chart from top to bottom, see below |
| `comment` | allowed at the top, in a step and in an action; not written to the output |

`body` is a list of elements with one key each:

- `{"step": "Fill"}`, `{"transition": "nLevel >= 10"}`, `{"jump": "Idle"}`
- `{"alternative": [[...], [...]]}`: one leg is taken. A leg starts with a transition and ends with a transition or a jump.
- `{"parallel": [[...], [...]]}`: all legs run. A leg starts and ends with a step.

Rules, all checked, all faults reported at once with their place in the chart:

- the chart starts with a step and ends with a jump; steps and transitions alternate;
- no jump into or out of a parallel leg;
- step, action and variable names differ from each other (upper and lower case count as the same);
- qualifiers `N S R P`, and with `time`: `L D SD DS SL`. `P1` and `P0` are refused: use `entry` and `exit`.
