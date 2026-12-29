# Plug Ledger

🇬🇧 [English](README.md) · 🇫🇷 **Français**

<!-- ha-marketplace:exclude-start -->
[![Validate](https://github.com/systemedomotiqueresilient/ha-plug-ledger/actions/workflows/validate.yml/badge.svg)](https://github.com/systemedomotiqueresilient/ha-plug-ledger/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/systemedomotiqueresilient/ha-plug-ledger)](https://github.com/systemedomotiqueresilient/ha-plug-ledger/releases)
<!-- ha-marketplace:exclude-end -->

**Combien vous coûte vraiment chaque appareil ? Commencez par le cœur de votre domotique.**

Plug Ledger transforme l'énergie mesurée par vos prises connectées et modules de mesure en euros, avec votre propre contrat : base ou heures pleines / heures creuses, prix datés et période de facturation. Tout reste local : pas de compte, pas de cloud, aucun tarif téléchargé.

- La machine qui fait tourner Home Assistant d'abord, puis tout appareil qui a un capteur d'énergie cumulée.
- Répartition heures pleines / heures creuses enregistrée au fil de l'eau, même pour une plage qui commence à la demie.
- Prix datés : un changement de prix garde les anciens prix pour le passé.

**Statut :** au catalogue du Marketplace de Home Assistant.

📖 **Page de l'intégration** : <https://www.systemedomotiqueresilient.fr/integrations/plug-ledger/>

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (Home Assistant 2026.11 et plus)

*Paramètres → Marketplace* → rechercher **Plug Ledger** → Installer.

### HACS (Home Assistant avant 2026.11)

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=systemedomotiqueresilient&repository=ha-plug-ledger&category=integration)

### Manuelle

Copier `custom_components/plug_ledger/` dans `/config/custom_components/` et redémarrer Home Assistant.
<!-- ha-marketplace:exclude-end -->

Home Assistant 2026.3 ou plus récent.

## Configuration

*Paramètres → Appareils et services → Ajouter une intégration → Plug Ledger*. La configuration tient en quatre écrans courts :

1. **L'hôte de Home Assistant** : le capteur d'énergie (kWh, Wh ou MWh) de la prise ou du compteur qui alimente la machine, un nom pour son appareil, et le téléphone admin. Sur un hyperviseur (Proxmox…), la mesure couvre toute la machine, toutes les machines virtuelles comprises.
2. **Contrat** : base (prix unique) ou heures pleines / heures creuses.
3. **Prix** : seulement ceux du contrat choisi, au kWh toutes taxes comprises, dans la devise de Home Assistant ; les plages d'heures creuses (`22:30-06:30`, `01:00-07:00, 12:00-14:00`, `22h30-6h30`) ; l'abonnement par mois (facultatif).
4. **Période de facturation** : la date du relevé de votre dernière facture, celle qu'elle annonce pour le suivant (approximative), et l'index du compteur qui y figure (facultatif).

Ensuite :

- **Ajouter un appareil mesuré** (page de l'intégration) : un par appareil, avec son capteur d'énergie et un nom. Un capteur qui ne donne que des watts : créez d'abord un compteur en kWh avec l'entrée native *Intégrale*.
- **Options** (roue dentée) : un menu pour changer les prix ou le contrat, saisir une nouvelle facture, ou changer le téléphone admin.
- **Reconfigurer** (menu ⋮) : changer le capteur d'énergie de l'hôte.

## Utilisation

### Capteurs de chaque appareil mesuré

| Capteur | Valeur |
| --- | --- |
| Coût hier | Hier, de minuit à minuit |
| Coût 7 derniers jours | Les 7 jours complets avant aujourd'hui |
| Coût du mois | Du 1er à maintenant |
| Coût facture en cours | Du dernier relevé à maintenant |
| Coût projeté facture en cours | Coût mesuré + coût moyen par jour × jours sans mesure et jours restants ; `projected_annual_cost` en attribut |

Les attributs donnent l'énergie (`energy_kwh`, `energy_peak_kwh`, `energy_off_peak_kwh`), la période, et `complete: false` quand la période a commencé avant la première mesure.

### Appareil Contrat

- **Abonnement facture en cours** : l'abonnement dû depuis le dernier relevé (prix mensuel × 12 / 365 par jour). Il appartient au logement, pas à un appareil.
- **Énergie facturée dernière période** : dès que deux factures ont un index, l'énergie entre les deux. `index_decreased: true` quand un index a baissé (possible avec des panneaux solaires plug-and-play sur certains compteurs) ; la valeur est alors affichée telle quelle.

## Prix et factures

### Changer les prix

*Options → Changer les prix ou le contrat* : choisissez le contrat, saisissez les prix, puis indiquez la nature du changement.

- **Modification** : les prix changent à partir d'une date (aujourd'hui par défaut). Les anciens prix restent pour les jours d'avant.
- **Correction** : les prix de la période de facturation en cours étaient faux. Ils sont corrigés depuis le début de la période ; les périodes passées gardent leurs prix.

Chaque jour est compté à ses propres prix. Un changement des plages d'heures creuses s'applique à l'énergie mesurée ensuite : la répartition est enregistrée au fil de l'eau.

### Saisir une facture

*Options → Saisir une nouvelle facture*, ou la réparation qui apparaît à la date de relevé estimée : la date réelle du relevé imprimée sur la facture clôt la période ; la facture annonce aussi la prochaine date estimée ; l'index du compteur est facultatif. Saisir de nouveau une facture à la même date la corrige.

## Mise à jour des données

- Chaque nouvelle valeur d'un capteur d'énergie suivi ajoute l'énergie depuis la valeur précédente. Une baisse de moins de 10 % est ignorée (bruit) ; une baisse plus forte est une remise à zéro du compteur.
- Les capteurs sont suivis par leur identifiant dans le registre des entités : les renommer ne change rien.
- Quand Home Assistant était arrêté, l'énergie mesurée entre-temps est répartie sur l'interruption (400 jours au plus).
- À minuit, les périodes avancent et les jours de plus de 800 jours sont supprimés.
- Le registre est enregistré dans `.storage/plug_ledger.<identifiant de l'entrée>` (inclus dans les sauvegardes de Home Assistant).

## Dépannage

- **Un coût reste inconnu** : le capteur d'énergie n'a pas encore donné de valeur exploitable (indisponible, ou unité autre que kWh, Wh ou MWh).
- **Le coût projeté est inconnu le premier jour** : il lui faut une heure de mesure.
- **Réparation « Capteur d'énergie de … introuvable »** : le capteur a été supprimé, ou son intégration n'est pas chargée. Les jours passés sont conservés ; choisissez un autre capteur (*Reconfigurer* pour l'hôte, ou supprimez puis ajoutez de nouveau l'appareil mesuré).
- **Un capteur sans identifiant unique** (certains capteurs YAML) est suivi par son nom d'entité : après un renommage, choisissez-le de nouveau.
- Les diagnostics (⋮ → *Télécharger les diagnostics*) donnent la configuration et le nombre de jours enregistrés, sans historique.

## Limites connues

- Les jours enregistrés avec un contrat base ont toute leur énergie en « heures pleines » : une correction ultérieure vers des prix heures pleines / heures creuses les compte au prix des heures pleines.
- La page de comparaison (mois en cours contre le même mois de l'an dernier, année civile ou année de facturation) arrive avec la prochaine version, dans le Hub SDR.

## Téléphone admin

Plug Ledger envoie ses alertes au téléphone de l'administrateur, un réglage commun aux intégrations SDR : il est prérempli d'après une autre intégration SDR qui le connaît déjà, et se change dans les options.

## Hub SDR

Plug Ledger n'a pas encore de panneau. Sa page dans le Hub SDR arrive avec la prochaine version.

## Suppression

1. *Paramètres → Appareils et services → Plug Ledger → ⋮ → Supprimer*.
2. La désinstaller : *Paramètres → Marketplace → Plug Ledger → ⋮ → Désinstaller* (ou HACS avant 2026.11).
3. Le fichier du registre et les réparations de l'intégration sont supprimés avec elle. Rien ne reste.

## Développement

```bash
pip install -r requirements_test.txt
pytest --cov
ruff check custom_components/ tests/
python tools/iqs_check.py custom_components/plug_ledger
```

## Contribuer

Les issues sont bienvenues. Les pull requests seulement après l'accord explicite du mainteneur dans une issue : voir [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT — voir [LICENSE](LICENSE).
