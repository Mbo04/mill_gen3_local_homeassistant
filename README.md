# Mill Gen 3 Local

Home Assistant-integrasjon for Mill Gen 3-ovner (panel, konveksjon, olje, Wi-Fi-stikk) som dekker hele det lokale REST-API-et. Den bruker ingen sky.

## Installasjon

**Manuelt:** kopier `custom_components/mill_gen3_local` til `/config/custom_components/` og restart HA.

**HACS:** legg repoet til som *Custom repository* (kategori Integration).

Deretter: *Innstillinger → Enheter og tjenester → Legg til integrasjon → Mill Gen 3 Local*. Skriv inn IP-en til ovnen. La API-nøkkel stå tom, med mindre du har satt en med `/set-api-key`.

Gi ovnen fast IP (DHCP-reservasjon) i ruteren.

## Entiteter

Endepunkter som ovnen svarer med feil på ved oppstart, regnes som ikke støttet, og entitetene deres opprettes ikke. Et eksempel er `limited-heating-power` på konveksjonsovner.

| Type | Entiteter |
|---|---|
| climate | Termostat. Av/på, måltemperatur (Normal) og preset for driftsmodus |
| sensor | Temperatur, rå temperatur, effekt (W), pådrag (%), driftsmodus, ferie start/slutt, ukeprogram, fastvare |
| binary_sensor | Varmer, åpent vindu, lås, skytilkobling |
| switch | Barnesikring, kommersiell lås, åpent vindu-deteksjon, grenser for kommersiell lås, skykommunikasjon (deaktivert som standard) |
| number | Normal-, komfort-, natt- og bortetemperatur, begrenset effekt, kalibrering, tidssone-offset, min/maks for kommersiell lås |
| select | Driftsmodus, prediktiv oppvarming, visningsenhet, regulatortype (deaktivert som standard) |
| button | Øk/senk temperatur 0,5 °C, restart |

## Tjenester (`mill_gen3_local.*`, mål: climate-entiteten)

| Tjeneste | Funksjon |
|---|---|
| `set_weekly_program` | `timers: [{day: mon, time: "06:30", type: Comfort}, ...]` |
| `overwrite_weekly_program` | Midlertidig overstyring: `type`, `duration` (min) |
| `set_non_repeatable_timers` | `timers: [{at: "2026-12-24 15:00", type: Normal}, ...]` (krever modus *Independent device*) |
| `set_vacation_mode` / `clear_vacation_mode` | Ferieperiode |
| `set_independent_temperature_now` | 0 = alltid varme, 99 = alltid av |
| `set_open_window_parameters` | Terskler for åpent vindu (felt du utelater, beholdes) |
| `set_commercial_lock_limits` | Min/maks ved kommersiell lås |
| `set_max_heater_power` | Ovnens merkeeffekt (W) |
| `set_pid_parameters` / `set_hysteresis_parameters` | Regulator (avansert) |
| `set_custom_name` | Navn lagret i ovnen |
| `send_command` | Kaller et hvilket som helst endepunkt og returnerer JSON-svaret |

Eksempel:

```yaml
action: mill_gen3_local.set_weekly_program
target:
  entity_id: climate.stue
data:
  timers:
    - {day: mon, time: "06:30", type: Comfort}
    - {day: mon, time: "22:30", type: Sleep}
    - {day: tue, time: "06:30", type: Comfort}
```

```yaml
action: mill_gen3_local.send_command
target:
  entity_id: climate.stue
data:
  endpoint: control-status
  method: GET
response_variable: svar
```

## Merknader

- Tidssone-offset synkroniseres automatisk med HA (også sommertid). Ukeprogram og timere krever i tillegg riktig driftsmodus.
- Tidsstempler for ferie og engangstimere sendes som lokal tid i Unix-minutter, slik Mill-dokumentasjonen beskriver.
- `soft-reset`, `hard-reset`, `ota-update`, `set-api-key` og `device-config` er bevisst ikke laget som knapper. Bruk `send_command` hvis du virkelig trenger dem.
- Kun testet mot en simulert ovn. Mill-dokumentasjonen har feil i flere eksempler, så meld fra hvis et felt ikke virker.
