# Project ANIMA

**Artificial Neural Intelligence and Motor Autonomy**

*Not programmed to live. Designed to learn.*

Project ANIMA is een lokaal experiment met autonome personages in een 3D-habitat. Elk personage heeft een eigen Python-brein dat zintuiglijke informatie omzet in acties en leert uit de gevolgen. Het dashboard toont de gegevens van het geselecteerde personage.

## Starten op Windows

Installeer Python 3.11 of hoger en Godot 4.4 of hoger. Open deze map in VS Code en kies via **Tasks: Run Task** de taak **Project ANIMA starten**. Vanuit een PowerShell-terminal kan het ook rechtstreeks:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

Het script maakt zo nodig `.venv`, start het brein en opent Godot. Sluit het Godot-venster om ook het brein te stoppen. Als Godot niet vindbaar is, geef het pad op met `-Godot 'C:\pad\naar\Godot.exe'`. Python gebruikt uitsluitend de standaardbibliotheek. Na installatie van de runtimes draait Project ANIMA offline.

## Personages plaatsen en observeren

EVO start direct met verkennen. Klik op **+ EVO** of **+ Atlas** en daarna op een vrije plek op de vloer. Met **Esc** annuleer je het plaatsen. Je kunt hetzelfde type vaker kiezen en maximaal 32 personages tegelijk observeren. Atlas is een robot met een eigen model en een lagere loopsnelheid. Kies een personage in het keuzemenu om zijn brein, behoeften en recente gebeurtenissen te volgen.

Wil je een personage weghalen, selecteer het in het keuzemenu, klik op **Verwijderen** en bevestig. Het personage verdwijnt uit de habitat en blijft weg na een herstart. Het opgeslagen geheugen blijft op schijf bewaard.

Voedsel, water, de rustplek, kratten en personages hebben botsingsvormen. Botst een personage tegen een ander personage, dan stoppen ze bij contact, deinzen ze allebei terug en registreren ze de botsing. Met de gekozen actie `use` kan een personage een bereikbare voorziening gebruiken of een personage begroeten. Een begroeting laat beide personages zwaaien en verlaagt hun sociale tekort.

Het dashboard toont de actuele beslissing, zintuiglijke aandacht, lichamelijke toestand, neurale activaties, synapsen en recente beloningen. Beweeg de muis over het netwerk om uitgaande gewichten per neuron te bekijken. Het scoreverschil toont hoe dicht de twee beste acties bij elkaar liggen. Pauze bevriest de acties. **Opslaan** schrijft de voltooide checkpoints van alle personages naar hun databasebestanden. **Laden** herstelt het geselecteerde personage vanuit zijn laatste voltooide cyclus. De snelheid wijzigt de uitvoeringstijd per actie, terwijl een cyclus dezelfde virtuele duur houdt.

## Fase 2 – Awareness

Open **Awareness** in het dashboard voor de kaart van het geselecteerde personage. Donker is onbekend, blauwgrijs is gezien, groen is bezocht en bruin is een waargenomen obstakel. De stippen geven herinnerde objecten weer en de blauwe lijn toont de geplande route. Beweeg over een cel voor de status, scroll om te zoomen, klik om het kaartbeeld op een cel te centreren en klik rechts om het personage weer te volgen.

Onder de kaart staan het doel en subdoel, de nieuwsgierigheid, de voorspelling per actie, de werkelijk gemeten uitkomst en de voorspellingsfout van de laatste actie. Hetzelfde paneel toont opgehaalde objectherinneringen en geleerde associaties met frequentie, leeftijd via de laatste cyclus en betrouwbaarheid. Wachten of rust gebruiken kan een eerdere overgang opnieuw aan het voorspellingsnetwerk aanbieden.

De kaart wordt opgebouwd uit kijkrichting, afstandsmetingen en eigen beweging. De kaart en het voorspellingsnetwerk worden per personage opgeslagen. Oude checkpoints krijgen bij het laden lege Awareness-systemen en behouden hun geleerde actiewaarden. De instelling `awareness: false` schakelt de extra verwerking uit voor een vergelijking met het reactieve systeem.

## Headless simulatie en tests

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Headless -Steps 500
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Voor de Godot-integratietest wijst `EVO_GODOT` naar het Godot 4-consoleprogramma. Met `EVO_RENDERED_TEST=1` opent die test kort een grafisch venster.

```powershell
$env:EVO_GODOT = 'C:\pad\naar\Godot_console.exe'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

De grafische simulatie bewaart het eerste personage onder `saves/evo.sqlite` en aanvullende personages in `saves/evo.sqlite.characters/`. Neem bij een back-up na het afsluiten beide mee. De headless modus test één personage en gebruikt standaard `saves/headless.sqlite`. Iedere afgeronde cyclus bewaart de ervaring, het lichaam, de netwerkgewichten en de toevalsstatus samen in één transactie. Herstarten herstelt de opgeslagen personages. Geef `-Save 'saves/experiment.sqlite'` op voor een afzonderlijke ontwikkelingsgeschiedenis. Gebruik één actief proces per opslagbestand. Gebruik voor reproduceerbare runs een nieuw bestand en dezelfde configuratie.

De leertaak oefent het gebruik van voedsel binnen bereik. Na 300 willekeurig gekozen oefenacties meet de test de geleerde beslissing op zes afstanden die tijdens training niet voorkomen. De meting beoordeelt een lokale interactievaardigheid. De code en testresultaten staan in [DEVELOPMENT.md](DEVELOPMENT.md).

Voer de Awareness-experimenten uit met drie seeds, twee trainingswerelden en vier ongeziene testwerelden:

```powershell
.\.venv\Scripts\python.exe -m evo.experiment --seeds 5 17 31 --training-steps 400
```

De uitvoer bevat de voorspellingsfout vóór en na training op 160 ongeziene overgangen per seed, het vinden van verborgen voedsel binnen 85 cycli, kaartcorrectie na verplaatsing en de vergelijking na herladen. [Methode, resultaten en mislukte runs](DEVELOPMENT.md).

## Configuratie

`configs/default.json` bevat onder meer het startzaad, de cyclusduur, de drempel voor willekeurige verkenning, de snelheid van behoefteverandering en de grootte van de verborgen laag. Gebruik voor een netwerk met een gewijzigde laagbreedte een nieuw opslagbestand. Voor een aangepaste configuratie kan `main.py --config pad.json --headless --save pad.sqlite` rechtstreeks worden gestart.

De simulatie betreft gemeten interne toestanden en gedrag. De waarden in het dashboard geven geen bewijs van bewustzijn.

