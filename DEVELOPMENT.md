# Ontwikkeling van Project ANIMA

## Geïmplementeerd

- Neutrale 3D-habitat met fysiek vaste items. Plaats maximaal 32 personages uit twee ontwerpen, een mensachtige EVO en een robot genaamd Atlas.
- Gescheiden Godot- en Python-processen. Godot voert vaste motorische primitieven en fysiologie uit. Python ontvangt een beperkt sensorpakket via TCP op IPv4-loopback en selecteert de actie.
- Zicht op basis van kleur, afstand, kijkhoek en afdekking met afzonderlijke invoer voor het dichtstbijzijnde personage. Onderlinge botsingen veroorzaken terugdeinzen en een gebeurtenis bij beide personages. Begroeten verlaagt het sociale tekort van beide personages en activeert een armgebaar.
- Een eigen netwerk met een tanh-laag en lineaire actie-uitgangen. Online TD-updates wijzigen beide lagen op basis van waargenomen behoefteverlichting en botsingen. De bewegingsvoorkeur is zichtbaar als vaste regel. De toevalsbron is gezaaid en wordt opgeslagen.
- Actuele informatie en acht recente ervaringen in werkgeheugen. SQLite bewaart ervaringen en versiegebonden checkpoints atomair. De interface ondersteunt pauzeren, hervatten, snelheden, opslaan en laden.
- Headless lichaam voor snelle experimenten met hetzelfde sensor- en actieformaat. VS Code-taken en één PowerShell-starter.

## Technische keuzes en beperkingen

`evo/brain.py` interpreteert de waarneming, houdt recente ervaringen bij, schat actiewaarden en verwerkt de gevolgen. Het netwerk gebruikt actuele zintuiglijke kenmerken. Het gebruikt de episodische geschiedenis nog niet voor planning. Elk personage leert en schrijft naar zijn eigen checkpoint. Bij het laden voegt de migratie vijf sociale netwerkverbindingen per neuron toe met aanvangsgewicht nul. Locaties in de ervaringslog dienen voor inspectie. Langetermijnplanning, emoties, taal en spraak zijn nog niet geïmplementeerd.

Het hoofdloze lichaam benadert beweging en obstakels in twee dimensies. Godot gebruikt een capsule, botsingen en zichtstralen. Metingen zijn per modus reproduceerbaar met een nieuw opslagbestand en dezelfde instellingen. Voorzorg bij architectuurwijzigingen bestaat uit het versienummer van het opgeslagen netwerk. De runtime gebruikt uitsluitend CPU en lokale bestanden. Het brein kan alleen de vijf acties uit het protocol aanvragen.

Herstel vindt plaats vanaf de laatste voltooide cyclus. Het ervaringslog groeit per cyclus. De 3D-wereld en de voorzieningen blijven tussen sessies op vaste locaties. De slaapplaats verlaagt vermoeidheid bij gebruik, zonder afzonderlijke slaaptoestand of liganimatie. Het dashboard toont het verschil tussen de beste scores als beslismarge, zonder kalibratie als kans. De vaste motoriek en het beperkte experiment maken geen aanspraak op aangeleerde navigatie vanuit willekeurige startposities.

## Testresultaten

- Python 3.13.1 en Godot 4.4.1. Vijf tests geslaagd, inclusief een grafische Godot-run met twee EVO's en één Atlas en afzonderlijk geheugen voor alle drie.
- De Godot-fysicatest controleert plaatsing, een botsing tegen een item, voedselgebruik, fysieke scheiding tussen personages, de reactie van beide personages en wederzijdse begroeting.
- Gecontroleerd in een venster van 720 × 450 pixels dat de volledige habitat naast het dashboard past. De tests controleren ook dat een verwijderd personage zijn botsingsvorm verliest en wegblijft na opnieuw verbinden.
- De leermeting ging met seed 17 van 3/6 naar 6/6 correcte interactie-uitkomsten na 300 oefenacties. Het resultaat bleef 6/6 na herladen van SQLite.
- De grafische Godot-test voltooide minstens twaalf cycli per personage en controleerde autonome verplaatsing.
- De zelfstandige headless starter hervatte het geheugenbestand. Na 500 cycli liepen twee vervolgruns door tot cyclus 540 en 550.

## Volgende ontwikkelingsstappen

1. Meet hulpbronnen zoeken in meerdere ongeziene werelden en voeg ruimtelijk herinneren toe.
2. Voeg associatief geheugen, voorspelde lichamelijke gevolgen en zelfstandige subdoelen toe.
3. Breid de motoriek uit met oppakken en objectmanipulatie. Voeg daarna langere slaapcycli en gecontroleerde netwerkplasticiteit toe.

