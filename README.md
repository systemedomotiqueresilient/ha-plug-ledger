# Plug Ledger

**What does each device really cost you? Start with the heart of your home automation.**
Plug Ledger turns the energy measured by your smart plugs and metering modules into money,
with your own contract: base or peak / off-peak, and your billing period.

[Français plus bas](#français)

> Version 0.1.1. A project of [SDR – Système Domotique Résilient](https://systemedomotiqueresilient.substack.com): local-first, no cloud, no third-party service.

## Why the Home Assistant host first?

Before knowing what a home or a radiator costs, know what the machine running Home Assistant costs.
An old gaming PC idling at 450 W uses about 3,900 kWh a year: at 0.20 per kWh, close to 790 a year,
just to run Home Assistant. A small dedicated box uses a few watts. Plug Ledger therefore asks for
the energy sensor of the host first; it is the only mandatory one.

## Features

- **The Home Assistant host, mandatory**: the plug or meter that powers the machine. On a hypervisor (Proxmox…) it measures the whole machine, every virtual machine included.
- **Any measured device**: a smart plug, a pilot wire module with metering (electric radiator), a DIN rail meter… Anything that gives a cumulative energy sensor in kWh, Wh or MWh. Added with *Add measured device* on the integration page.
- **Your contract**: base (single price), or peak / off-peak with your off-peak ranges, even those that cut the hour (22:30-06:30) or come twice a day (01:00-07:00, 12:00-14:00).
- **Peak / off-peak split recorded as it happens**: the energy between two values of a meter is shared in proportion to time, cut at midnight and at the off-peak boundaries, daylight saving days included. Home Assistant's hourly statistics alone cannot do that for a range starting at half past.
- **Five cost sensors per device**: yesterday, last 7 days, this month, current bill (since the last meter reading), and the **projected cost of the current bill**, useful from day one (with the projected yearly cost as an attribute).
- **Billing period**: the last reading date of your bill and the next one it announces (approximate). When that date comes, a **repair** asks for the actual date printed on the new bill, which closes the period. The admin phone gets one reminder.
- Admin phone convention shared by the SDR integrations. Nothing leaves your network.

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=systemedomotiqueresilient&repository=ha-plug-ledger&category=integration)

### Marketplace (Home Assistant 2026.11 and newer)

1. *Settings → Marketplace*, search for **Plug Ledger**. Until it is listed in the default catalog: *Add from link* (top right) → `https://github.com/systemedomotiqueresilient/ha-plug-ledger` → *Add*.
2. *Install*, choose the version, *Install*.
3. The integration page opens: add **Plug Ledger** (otherwise *Settings → Devices & services → Add integration*).

### HACS (Home Assistant 2026.3 to 2026.10)

1. HACS → ⋮ → *Custom repositories* → `https://github.com/systemedomotiqueresilient/ha-plug-ledger`, category *Integration*.
2. Install **Plug Ledger**, then restart Home Assistant (*Settings → System → Restart*).
3. *Settings → Devices & services → Add integration → Plug Ledger*.

### Manual

Copy `custom_components/plug_ledger` into your `config/custom_components/` folder, restart, then add the integration.
<!-- ha-marketplace:exclude-end -->

Requires Home Assistant **2026.3** or newer.

## Configuration

Setup has two steps.

| Field | Description |
| --- | --- |
| Energy of the Home Assistant host | Cumulative energy sensor (device class *energy*) of the host's plug or meter. |
| Name | Name of the device created for the host (default *Home Assistant*). |
| Admin phone | Optional notification target, suggested from the other SDR integrations. |
| Contract | *Base* or *Peak / off-peak*. |
| Prices per kWh | Taxes included, in the currency of Home Assistant. Base price, or peak and off-peak prices. |
| Off-peak ranges | Local times, e.g. `22:30-06:30` or `01:00-07:00, 12:00-14:00` (`22h30-6h30` also accepted). |
| Last meter reading | Date of the reading on your last bill: start of the current billing period. |
| Next reading (estimated) | Date announced by your last bill. |

- **Options** (cog of the integration): contract, prices, ranges, dates and admin phone.
- **Reconfigure** (⋮ menu): change the host's energy sensor.
- **Add measured device**: one per device, with its energy sensor and a name. Delete it from the same page.

A sensor that only gives watts: create a kWh meter first with the built-in *Integral* helper (*Settings → Devices & services → Helpers → Create helper → Integral sensor*, method *Left*), then choose that meter.

## Entities

For the host and for each measured device, one device with:

| Sensor | Value | Main attributes |
| --- | --- | --- |
| Cost yesterday | Yesterday, midnight to midnight | `energy_kwh`, `energy_peak_kwh`, `energy_off_peak_kwh`, `period_start`, `period_end`, `data_since`, `complete` |
| Cost last 7 days | The 7 complete days before today | same |
| Cost this month | From the 1st to now | same |
| Cost current bill | From the last reading to now | same |
| Projected cost current bill | Measured cost + average daily cost × days without data and days left | `measured_cost`, `average_daily_cost`, `average_based_on_days`, `estimated_days`, `projected_annual_cost` |

`complete: false` means the period started before the first measurement: the value covers only part of it.
The host device also has the diagnostic sensor *Admin phone*.

## How data is updated

- Every new value of a followed energy sensor adds the energy since the previous value. A dip of less than 10 % is ignored (noise); a larger drop is a meter reset.
- When Home Assistant was stopped, the energy measured meanwhile is spread over the gap (400 days at most).
- At midnight the periods move and days older than 800 days are dropped.
- The ledger is saved in `.storage/plug_ledger.<entry id>` (part of Home Assistant backups), a minute after changes and when Home Assistant stops.

## Use cases

- How much does my Home Assistant host cost per year? Is a low-power box worth buying?
- What did the electric radiator of the living room cost this month?
- How much of my current bill comes from the devices I measure?

## Known limitations

- **Version 0.1 applies the current prices to every past day.** Dated tariffs (correction or change, with the previous prices kept for the previous periods) come in the next version.
- A change of the off-peak ranges applies to the energy measured from then on (the split is recorded as it happens).
- The subscription (standing charge) is not handled yet.
- The quality of the result is that of your meters: prefer plugs with a reliable cumulative energy counter.

## Troubleshooting

- **A cost stays unknown**: the energy sensor has not given a usable value yet (unavailable, or unit other than kWh, Wh or MWh).
- **The projected cost is unknown on the first day**: it needs one hour of measurement.
- **Renamed sensor**: Plug Ledger follows the sensor by its entity registry id, so renaming it changes nothing. A sensor without unique ID (some YAML sensors) is followed by its entity ID: after renaming it, choose it again.
- **Repair "Energy sensor of … not found"**: the sensor was deleted or its integration is not loaded. Past days are kept; choose another sensor (*Reconfigure* for the host, or delete and add again the measured device).
- **The values look too high after replacing a plug**: add the new plug as a new device, or use *Reconfigure* for the host; the counter of the new plug is never mixed with the old one.
- Diagnostics (⋮ → *Download diagnostics*) give the configuration and the number of recorded days, no history.

## Removal

*Settings → Devices & services → Plug Ledger → ⋮ → Delete*. With the Marketplace, *Delete and uninstall* does both in one step; with HACS, remove it in HACS afterwards.
The ledger file of the integration is deleted with it: a new setup starts a new ledger.

## Privacy

No internet access, no account, no telemetry. Diagnostics hide the admin phone and contain no measurement history.

## Contributing

Issues are welcome. Pull requests only after the maintainer's explicit approval in an issue: see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Français

**Combien vous coûte vraiment chaque appareil ? Commencez par le cœur de votre domotique.**
Plug Ledger transforme l'énergie mesurée par vos prises connectées et modules de mesure en euros,
avec votre propre contrat : base ou heures pleines / heures creuses, et votre période de facturation.

### Pourquoi l'hôte de Home Assistant d'abord ?

Avant de connaître le coût d'un logement ou d'un radiateur, il faut connaître celui de la machine
où tourne Home Assistant. Un vieux PC gaming à 450 W au repos consomme environ 3 900 kWh par an :
à 0,20 € le kWh, près de 790 € par an rien que pour faire tourner Home Assistant. Un petit boîtier
dédié consomme quelques watts. Plug Ledger demande donc d'abord le capteur d'énergie de l'hôte :
c'est le seul obligatoire.

### Fonctions

- **L'hôte de Home Assistant, obligatoire** : la prise ou le compteur qui alimente la machine. Sur un hyperviseur (Proxmox…), la mesure couvre toute la machine, toutes les machines virtuelles comprises.
- **Tout appareil mesuré** : prise connectée, module fil pilote avec mesure (radiateur électrique), compteur modulaire… Tout ce qui fournit un capteur d'énergie cumulée en kWh, Wh ou MWh. Ajout par *Ajouter un appareil mesuré* sur la page de l'intégration.
- **Votre contrat** : base (prix unique), ou heures pleines / heures creuses avec vos plages, même celles qui coupent l'heure (22:30-06:30) ou qui reviennent deux fois par jour (01:00-07:00, 12:00-14:00).
- **Répartition HP/HC enregistrée au fil de l'eau** : l'énergie entre deux valeurs d'un compteur est répartie au prorata du temps, coupée à minuit et aux bornes des heures creuses, jours de changement d'heure compris. Les statistiques horaires de Home Assistant ne le permettent pas seules pour une plage qui commence à la demie.
- **Cinq capteurs de coût par appareil** : hier, 7 derniers jours, mois en cours, facture en cours (depuis le dernier relevé), et le **coût projeté de la facture en cours**, utile dès le premier jour (avec le coût annuel projeté en attribut).
- **Période de facturation** : la date du dernier relevé de votre facture et la prochaine qu'elle annonce (approximative). À cette date, une **réparation** demande la date réelle figurant sur la nouvelle facture, qui clôt la période. Le téléphone admin reçoit un rappel.
- Convention « téléphone admin » commune aux intégrations SDR. Rien ne sort de votre réseau.

### Installation

<!-- ha-marketplace:exclude-start -->
**Marketplace (Home Assistant 2026.11 et plus)** : *Paramètres → Marketplace*, rechercher **Plug Ledger**. Tant qu'elle n'est pas au catalogue : *Ajouter grâce à un lien* (en haut à droite) → `https://github.com/systemedomotiqueresilient/ha-plug-ledger` → *Ajouter*, puis *Installer*. La page d'ajout de l'intégration s'ouvre ensuite.

**HACS (Home Assistant 2026.3 à 2026.10)** : HACS → ⋮ → *Dépôts personnalisés* → `https://github.com/systemedomotiqueresilient/ha-plug-ledger`, catégorie *Intégration* ; installer **Plug Ledger**, redémarrer (*Paramètres → Système → Redémarrer*), puis *Paramètres → Appareils et services → Ajouter une intégration → Plug Ledger*.
<!-- ha-marketplace:exclude-end -->

Home Assistant **2026.3** ou plus récent.

### Configuration

- **Étape 1** : capteur d'énergie de l'hôte, nom de l'appareil, téléphone admin (facultatif).
- **Étape 2** : contrat (base ou HP/HC), prix au kWh TTC, plages d'heures creuses (`22:30-06:30`, ou `22h30-6h30`), date du dernier relevé et date estimée du prochain.
- **Options** (roue dentée) : contrat, prix, plages, dates, téléphone admin. **Reconfigurer** (menu ⋮) : changer le capteur de l'hôte. **Ajouter un appareil mesuré** : un par appareil.
- Un capteur en watts seulement : créez d'abord un compteur en kWh avec l'entrée native *Intégrale* (méthode *Gauche*).

### Dépannage

- **Capteur renommé** : Plug Ledger suit le capteur par son identifiant dans le registre des entités : le renommer ne change rien. Un capteur sans identifiant unique (certains capteurs YAML) est suivi par son nom d'entité : après un renommage, choisissez-le de nouveau.
- **Réparation « Capteur d'énergie de … introuvable »** : le capteur a été supprimé, ou son intégration n'est pas chargée. Les jours passés sont conservés ; choisissez un autre capteur (*Reconfigurer* pour l'hôte, ou supprimez puis ajoutez de nouveau l'appareil mesuré).

### Limites connues

- **La version 0.1 applique les prix actuels à tous les jours passés.** Les tarifs datés (correction ou modification, anciens prix conservés pour les périodes passées) arrivent avec la prochaine version.
- Un changement des plages d'heures creuses s'applique à l'énergie mesurée ensuite.
- L'abonnement n'est pas encore pris en compte.

### Suppression

*Paramètres → Appareils et services → Plug Ledger → ⋮ → Supprimer*. Le fichier du registre de l'intégration est supprimé avec elle : une nouvelle installation repart d'un registre vide.

### Contribuer

Les issues sont bienvenues. Les pull requests seulement après l'accord explicite du mainteneur dans une issue : voir [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
