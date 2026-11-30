# Ontwikkeling van Project ANIMA

## Geïmplementeerd

- Neutrale 3D-habitat met fysiek vaste items. Plaats maximaal 32 personages uit twee ontwerpen, een mensachtige EVO en een robot genaamd Atlas.
- Gescheiden Godot- en Python-processen. Godot voert vaste motorische primitieven en fysiologie uit. Python ontvangt een beperkt sensorpakket via TCP op IPv4-loopback en selecteert de actie.
- Zicht op basis van kleur, afstand, kijkhoek en afdekking met afzonderlijke invoer voor het dichtstbijzijnde personage. Onderlinge botsingen veroorzaken terugdeinzen en een gebeurtenis bij beide personages. Begroeten verlaagt het sociale tekort van beide personages en activeert een armgebaar.
- Een eigen netwerk met een tanh-laag en lineaire actie-uitgangen. Online TD-updates wijzigen beide lagen op basis van waargenomen behoefteverlichting en botsingen. De bewegingsvoorkeur is zichtbaar als vaste regel. De toevalsbron is gezaaid en wordt opgeslagen.
- Actuele informatie en acht recente ervaringen in werkgeheugen. SQLite bewaart ervaringen en versiegebonden checkpoints atomair. De interface ondersteunt pauzeren, hervatten, snelheden, opslaan en laden.
- Headless lichaam voor snelle experimenten met hetzelfde sensor- en actieformaat. VS Code-taken en één PowerShell-starter.

## Technische keuzes en beperkingen

`evo/brain.py` interpreteert de waarneming, schat actiewaarden en verwerkt de gevolgen. Elk personage leert en schrijft naar zijn eigen checkpoint. De oudere migratie van netwerkversie 1 voegt vijf sociale invoergewichten met waarde nul toe. Awareness voegt optionele velden toe aan de bestaande SQLite-checkpoints en TCP-pakketten. Een checkpoint zonder deze velden krijgt bij het laden lege Awareness-systemen. Emoties, taal en spraak vallen buiten deze implementatie.

Het hoofdloze lichaam benadert beweging en obstakels in twee dimensies. Godot gebruikt een capsule, botsingen en zichtstralen. Metingen zijn per modus reproduceerbaar met een nieuw opslagbestand en dezelfde instellingen. Voorzorg bij architectuurwijzigingen bestaat uit het versienummer van het opgeslagen netwerk. De runtime gebruikt uitsluitend CPU en lokale bestanden. Het brein kan alleen de vijf acties uit het protocol aanvragen.

Herstel vindt plaats vanaf de laatste voltooide cyclus. Het ervaringslog groeit per cyclus. De 3D-wereld en de voorzieningen blijven tussen gewone sessies op vaste locaties. De slaapplaats verlaagt vermoeidheid bij gebruik en kan herhaling van ervaringen activeren. Er is geen afzonderlijke slaaptoestand. De beslismarge in het dashboard is een scoreverschil.

## Awareness-architectuur

- `evo/memory.py` registreert bezochte, geziene en geblokkeerde rastercellen op basis van proprioceptie, objectwaarneming en een waaier van 17 dieptestralen. Een oud object verdwijnt uit het geheugen wanneer een straal door zijn vroegere locatie reikt en de overeenkomstige waarneming ontbreekt. Botsingen kunnen tijdelijk een doorgang blokkeren.
- Associaties slaan per zichtbare aanwijzing en handeling de gemeten verandering van behoeften, variantie, frequentie en laatste cyclus op. Betrouwbaarheid neemt af bij tegenstrijdige of oude ervaringen. De planner gebruikt bij voorzieningen geleerde effecten en huidige behoeften. Onbekende voorzieningen kunnen een tijdelijk onderzoeksdoel worden.
- `evo/prediction.py` leert online de volgende overgang per actie met een eigen neuraal netwerk. De uitgangen schatten zijwaartse en voorwaartse verplaatsing, draaiing, botsing, veranderingen in behoeften, volgende waarnemingen en interactie-uitkomst. In rust kan het brein een eerdere overgang met een grote resterende fout herhalen. Het geheugen voor deze herhaling bevat maximaal 48 overgangen.
- `evo/planning.py` kiest doelen, zoekt een route met A*, stelt een volgend routepunt als subdoel in en evalueert vijf motorische acties met de route, voorspellingen en geleerde actiewaarden. De routezoeker maakt daarbij gebruik van grove vaste motorische schattingen. Bij uitblijvende voortgang volgt herplanning en een wachttijd voor het opgegeven doel. Nieuwsgierigheid gebruikt nieuw ontdekte cellen en objecten en de afnemende bijdrage van voorspellingsfouten bij herhaalde bezoeken.
- De kaart en voorspelling zijn benaderingen. De rasterresolutie is één meter. Een obstakelrand kan daarom een fysiek onhaalbare doorgang opleveren. Objectidentiteit wordt afgeleid uit kleur en nabijheid. Gevolgen van gelijktijdige handelingen van verschillende personages kunnen bijdragen aan eenzelfde trainingsovergang.

## Testresultaten

- Python 3.13.1 en Godot 4.4.1. Vijf tests geslaagd, inclusief een grafische Godot-run met twee EVO's en één Atlas en afzonderlijk geheugen voor alle drie.
- De Godot-fysicatest controleert plaatsing, een botsing tegen een item, voedselgebruik, fysieke scheiding tussen personages, de reactie van beide personages en wederzijdse begroeting.
- Gecontroleerd in een venster van 720 × 450 pixels dat de volledige habitat naast het dashboard past. De tests controleren ook dat een verwijderd personage zijn botsingsvorm verliest en wegblijft na opnieuw verbinden.
- De leermeting ging met seed 17 van 3/6 naar 6/6 correcte interactie-uitkomsten na 300 oefenacties. Het resultaat bleef 6/6 na herladen van SQLite.
- De grafische Godot-test voltooide minstens twaalf cycli per personage en controleerde autonome verplaatsing.
- De zelfstandige headless starter hervatte het geheugenbestand. Na 500 cycli liepen twee vervolgruns door tot cyclus 540 en 550.

## Awareness-experimenten

De uitgebreide testsuite slaagde met negen tests, inclusief de bestaande interacties en een grafische Godot-run met het Awareness-tabblad actief.

Met `python -m evo.experiment --seeds 5 17 31 --training-steps 400` krijgt elk getraind brein 400 overgangen uit twee trainingswerelden. De voorspellingsmeting gebruikt per seed 160 afzonderlijke overgangen uit vier andere werelden. Voor navigatie krijgt het brein één zintuiglijke waarneming van de voedselbron, waarna het lichaam van de bron weg kijkt. In afgedekte werelden wordt de hindernis pas na de eerste waarneming geplaatst. Succes betekent dat het lichaam binnen 85 cycli daadwerkelijk voedsel gebruikt en honger afneemt. De instellingen voor locomotie, fysiologie en evaluatiebudget zijn voor alle varianten gelijk. De gerapporteerde MSE middelt over verschillende schalen en eenheden.

| Seed | MSE vóór training | MSE na training | Na herladen |
| --- | ---: | ---: | --- |
| 5 | 0,1269 | 0,0274 | Identiek |
| 17 | 0,1275 | 0,0258 | Identiek |
| 31 | 0,1224 | 0,0277 | Identiek |

| Navigatievariant | Succes per testwereld over drie seeds | Totaal |
| --- | --- | ---: |
| Awareness, getraind, met eerdere waarneming | 3/3 · 3/3 · 0/3 · 1/3 | 7/12 |
| Awareness, ongetraind, met eerdere waarneming | 3/3 · 3/3 · 3/3 · 0/3 | 9/12 |
| Awareness, getraind, zonder eerdere waarneming | 3/3 · 3/3 · 2/3 · 3/3 | 11/12 |
| Reactief, getraind | 0/3 · 0/3 · 0/3 · 0/3 | 0/12 |
| Reactief, ongetraind | 0/3 · 0/3 · 0/3 · 0/3 | 0/12 |

Na een eerdere waarneming duurden de geslaagde getrainde runs in de eerste twee werelden respectievelijk 12 en 16 cycli. Zonder eerdere waarneming duurde dat 32 en 35 cycli. In de moeilijkere werelden leidde de herinnering regelmatig tot een mislukte route. Training verbeterde de voorspelfout in alle seeds, terwijl het navigatiesucces met een eerdere waarneming daalde van 9/12 naar 7/12. Herplanning en het afwaarderen van een mislukte herinnerde route zijn dus de voornaamste open problemen. De kaart corrigeerde de positie van verplaatst voedsel in 4/4 werelden. De tests verifiëren ook dat kaart, associaties, plannen en voorspellingen na een checkpoint behouden blijven.

## Volgende ontwikkelingsstappen

1. Meet kaartcorrectie en terugvinden tijdens langere scenario's en in echte Godot-werelden. De huidige vergelijking gebruikt de headless simulatie.
2. Vergelijk alternatieve routes na meerdere mislukte doorgangen en evalueer voorspelfouten per uitgang.
3. Breid de motoriek uit met oppakken en objectmanipulatie.

