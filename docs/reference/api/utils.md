# utils

!!! user "In plain words"
    Helpers used everywhere: reading the settings files (`config.yaml` and the experiment's own settings), checking
    that every setting name is spelled correctly, and the dark colour theme shared by the three operator windows
    (run console, calibration wizard, simulator). If you mistype a setting, the error with the suggested correct
    name comes from here.

## Overview

- **`utils.config_loader`**: Reads `config.yaml` and the experiment's settings file, and applies one-off `--set` changes. Loads the root `config.yaml` and deep-merges the experiment's YAML over it (`load_config(exp_id)`); `load_rig_config()` reads only the root file. `set_dotted(cfg, "a.b[i].c", value)` applies a `--set` override: value parsed as YAML, list indices allowed, and (strict, the default) the key must already exist.

    *Key names:* `deep_merge`, `load_rig_config`, `load_config`, `set_dotted`

- **`utils.config_schema`**: The list of every allowed setting name, so that a misspelt setting is refused instead of silently ignored. Which keys exist. `LEAF` (any value), `OPEN` (free keys, e.g. metadata vocabularies, per-stage CPU maps) or a dict of children (closed section). `validate` rejects unknown keys with the nearest valid name (`difflib`); `validate_experiment_file` allows only `experiment:` (and `legacy:`) in experiment YAML; `validate_override` checks `--set` keys. Tracker keys are derived from `TrackerParams` fields.

    *Key names:* `schema`, `validate`, `validate_experiment_file`, `validate_override`, `ConfigError`

- **`utils.theme`**: The shared look (dark colours, button styles) of the run console, the review form and the calibration wizard. `app()` returns the `QApplication` with the Fusion style, dark palette and shared style sheet. Widgets opt into accents by object name: `primary`, `danger`, `seg`, `chip`, `tag`, `problems`, `big`.

    *Key names:* `app`

Full key list, merge order and `--set` syntax: [Configuration keys](../configuration.md). Adding a key:
[Development](../../development/index.md#adding-a-configuration-key).

## Example: load, override and validate

```python title="What --set does"
from flyclopszero.utils.config_loader import load_config, set_dotted

cfg = load_config("strip/gradient_motion")          # config.yaml <- experiment YAML
set_dotted(cfg, "display.late_latch_ms", "4")
print(cfg["display"]["late_latch_ms"])              # 4
set_dotted(cfg, "display.late_latch_m", "3")        # typo
```

```text
4
ConfigError: --set display.late_latch_m: unknown config key 'late_latch_m' (did you mean 'late_latch_ms'?)
```

::: flyclopszero.utils.config_loader

::: flyclopszero.utils.config_schema

::: flyclopszero.utils.theme

## See also

- [Configuration keys](../configuration.md), [Command line](../cli.md) (`--set`).
- [Development: adding a configuration key](../../development/index.md#adding-a-configuration-key).
