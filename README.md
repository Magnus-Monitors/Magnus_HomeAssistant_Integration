# Magnus Monitors for Home Assistant

Shows the oil level, usage and time to empty of every tank on your [Magnus Monitors](https://magnusmonitors.com) account in Home Assistant, and lets you automate on them.

Each tank becomes a device with up to 12 entities. Every tank on the account is added automatically, including tanks added later. A **Magnus Tank** dashboard card comes with the integration.

## Installation

[![Open Magnus Monitors in your Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Magnus-Monitors&repository=Magnus_HomeAssistant_Integration&category=integration)

The button opens Magnus Monitors in your Home Assistant, in the Marketplace or in HACS. To find it yourself:

**Home Assistant 2026.11 or newer (Marketplace)**

1. Go to **Settings → Marketplace** and search for **Magnus Monitors**.
2. Open it and select **Install**. If Home Assistant asks for a restart, restart it.
3. The setup page opens after the installation. If it doesn't, go to **Settings → Devices & services → Add integration → Magnus Monitors**.

**Home Assistant 2026.3 to 2026.10 (HACS)**

1. In [HACS](https://hacs.xyz), search for **Magnus Monitors** and download it.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Magnus Monitors**.

Requires Home Assistant 2026.3 or newer.

## Setup

Setup asks for one thing: **API token**. Paste the token you received from Magnus Monitors. It works with or without a leading `Bearer `, and stray spaces or line breaks are ignored.

The token is checked against the Magnus API before it is saved. The same account can only be added once.

| Error | Meaning |
| --- | --- |
| Invalid authentication | Magnus rejected the token. Check you pasted the whole token. |
| Failed to connect | The Magnus API could not be reached. Try again later. |
| Unexpected error | The API answered with something unexpected. See the log. |

To change the token later, open the integration and choose **Reconfigure**. If Magnus rejects the saved token while running, Home Assistant asks you to re-authenticate. Both only accept a token for the same account.

## Entities

Entity IDs below use a tank named "House tank".

| Entity | Example ID | Unit | Notes |
| --- | --- | --- | --- |
| Level | `sensor.house_tank_level` | % | 0–100 |
| Volume | `sensor.house_tank_volume` | L | Oil in the tank |
| Oil to fill | `sensor.house_tank_oil_to_fill` | L | Capacity minus volume |
| Usage rate | `sensor.house_tank_usage_rate` | L/d | Magnus's average daily usage; only when Magnus reports one |
| Days to empty | `sensor.house_tank_days_to_empty` | d | Volume ÷ usage rate; only when usage is above 0 |
| Low level | `binary_sensor.house_tank_low_level` | — | On while Magnus has an open low-level alert |
| Refill | `event.house_tank_refill` | — | Fires `refilled` when the level rises 10 points or more |
| Capacity | `sensor.house_tank_capacity` | L | Diagnostic |
| Alert threshold | `sensor.house_tank_alert_threshold` | % | Diagnostic; the alert level set in the Magnus app |
| Content | `sensor.house_tank_content` | — | Diagnostic, e.g. `Heating Oil` |
| Last reading | `sensor.house_tank_last_reading` | timestamp | Diagnostic |
| Battery | `sensor.house_tank_battery` | % | Diagnostic |

An entity is only created when Magnus reports a value for it, so a tank without a usage rate has no Usage rate or Days to empty sensor.

Data is fetched once an hour. Monitors usually send a reading a few times a day, so a shorter interval would not show new data sooner.

## History

When a tank is added, the integration imports its past readings from Magnus into the Level and Volume sensors' own long-term statistics. The tank's history, in the History panel or by clicking a sensor, then goes back months instead of starting at installation.

- Tanks with smoothing (the default) get Magnus's smoothed daily levels for the last 3 months. If Magnus has none, the raw readings are used instead.
- Tanks with smoothing disabled in Magnus get the raw readings, up to the 500 most recent.

Details:

- Only hours before the sensor was created are written, so nothing Home Assistant recorded itself is overwritten. Older data shows as hourly averages (with min and max), not individual readings.
- The import starts once Home Assistant has compiled the sensor's first hourly statistics, so a new tank's history appears within about two hours of adding it.
- It runs once per tank. A failed import is tried again on the next hourly update.
- Volume is level × the tank's capacity, and only imported when Magnus reports a capacity. It follows the unit the Volume sensor's statistics use.
- Values are the levels Magnus reports, without the app's 80 % "nearly full" cap or "usable content" adjustment.
- History needs the recorder, which is on by default.

## Automations

All of these can be built in the automation editor without YAML.

- **Level below a number you choose**: a Numeric state trigger on the Level sensor, or the device trigger "Level changes" on the tank's device page.
- **Nearly empty**: a Numeric state trigger on Days to empty below, say, 7.
- **Magnus low-level alert**: a State trigger on the Low level binary sensor turning on.
- **Delivery arrived**: a State trigger on the Refill event entity. The event has `previous_level` and `new_level` attributes.

```yaml
automation:
  - alias: "Oil tank below 20%"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.house_tank_level
        below: 20
    actions:
      - action: notify.mobile_app_phone
        data:
          message: >-
            House tank is at {{ states('sensor.house_tank_level') }}%,
            about {{ states('sensor.house_tank_days_to_empty') | round(0) }} days left.

  - alias: "Oil delivered"
    triggers:
      - trigger: state
        entity_id: event.house_tank_refill
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type == 'refilled' }}"
    actions:
      - action: notify.mobile_app_phone
        data:
          message: >-
            Tank refilled from {{ trigger.to_state.attributes.previous_level }}%
            to {{ trigger.to_state.attributes.new_level }}%.
```

### Blueprint

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FMagnus-Monitors%2FMagnus_HomeAssistant_Integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmagnus_monitors%2Ftank_level_alert.yaml)

**Magnus tank level alert** takes a tank's Level sensor, a threshold (default 20 %), whether to also fire on the Magnus low-level alert, and the actions to run. It fires once when the level crosses below the threshold, not on every reading. Actions can use `{{ tank_name }}`, `{{ tank_level }}` and `{{ reason }}`.

## Dashboard card

The **Magnus Tank** card shows one tank like the Magnus app: the Magnus logo and tank name, a level gauge, average usage, time to empty, capacity and content. It is installed with the integration; there is nothing else to download or register.

1. After adding the integration, refresh the browser once.
2. Edit a dashboard → **Add card** → **Magnus Tank**. The first tank is preselected; pick another tank's Level sensor to change it.
3. Add one card per tank.

Only the Level sensor is chosen; the card finds the tank's other sensors itself. The optional `name` option overrides the title:

```yaml
type: custom:magnus-tank-card
entity: sensor.house_tank_level
name: House
```

The gauge is green above the alert threshold + 10 points, amber within 10 points of it, and red at or below it. Values Magnus does not report show as "—". The card follows the light and dark themes.

## Token storage

The token is stored in Home Assistant's config entry storage (`.storage/core.config_entries`) like every other integration credential. It is not encrypted, so protect your backups.

## Removal

1. **Settings → Devices & services → Magnus Monitors → ⋮ → Delete**.
2. Optionally uninstall it in the Marketplace (or remove it in HACS) and restart.

## Troubleshooting

- **All entities unavailable**: the API could not be reached on the last poll. Entities recover on the next successful update; the log notes the outage and the recovery once each.
- **Re-authentication requested**: Magnus rejected the token. Paste a new token from Magnus Monitors.
- **A tank is missing**: it only appears once Magnus returns it for your account. Removed tanks lose their device on the next update.
- **Battery shows nothing**: the monitor reports its battery in a unit the integration does not recognise yet.
- **The card is not in the card picker**: refresh the browser (or clear its cache) after installing or updating the integration.
- Enable debug logging for `custom_components.magnus_monitors` to see request outcomes. Response bodies are never logged.

## Known limitations

- Read-only: thresholds, notifications and top-up orders stay in the Magnus app.
- The Refill event compares consecutive readings since Home Assistant started; a delivery during a restart is not reported.
- History is imported once per tank; later readings come in through the Level and Volume sensors. Deleting a tank's sensor statistics does not bring the import back until the sensor is recreated.
- Home Assistant has no litres-per-day unit, so Usage rate has no device class and cannot be converted to other units.
- English only for now.

## Development

```bash
pip install -r requirements_test.txt
pip install home-assistant-frontend==<version from homeassistant/components/frontend/manifest.json>
pytest --cov
```

Tests run the integration's API client (`custom_components/magnus_monitors/api/`) against a copy of a live API response (`tests/components/magnus_monitors/fixtures/mytanks.json`).

The card lives in `custom_components/magnus_monitors/www/`. To preview it without Home Assistant, run `python3 -m http.server` in the repo root and open `/dev/card_preview.html` (add `#dark` for dark mode). Keep `CARD_VERSION` in the card equal to `version` in `manifest.json`; a test checks this.

Licensed under Apache-2.0.

