# AI-Deep Monitor — Kit Client V2 Preview

[Client Kit V2 · v2.0.16](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-v2.md) · [Claude–Ollama · v1.2.0-dev.18](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-claude.md) · [Simulateur APC · v1.2.4](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/installation-apc.md)

[Commandes de mise à jour des trois kits](docs/mise-a-jour-kits.md)

[Guide V2.0.16 · Import, analyse visuelle Ollama et découpage automatique](docs/import-documents-ollama.md)

Ce kit installe la V2 dans un dossier et un projet Docker dédiés. Ports locaux par défaut : 8182 (interface) et 8012 (API). Une installation V1 doit conserver son kit et son dossier.


Kit public d'installation, de mise a jour et de maintenance d'AI Deep Monitor.
Il ne contient pas les sources React ou API de l'application, uniquement
l'agent terminal local restreint. L'application est livree sous forme d'images
Docker privees publiees sur GHCR.

Le kit suit un canal permanent sans numero de version propre. La version
applicative installee par defaut est `v2.0.16`.

Le guide pas a pas est disponible dans
[docs/installation.md](docs/installation.md).

## Organisation du depot

```text
ai-deep-monitor-client-kit-v2/
|-- ai-deep-monitor.sh       # point d'entree Linux et Jetson
|-- AI-Deep-Monitor.cmd      # double-clic Windows vers le menu
|-- ai-deep-monitor.ps1      # point d'entree PowerShell
|-- deploy/                  # definition Docker Compose
|-- docs/                    # guide d'installation
|-- host_terminal_agent/     # agent local restreint Windows/Linux/Jetson
|-- host_storage_agent/      # montage des disques de donnÃ©es Linux
|-- scripts/                 # implementation interne Linux et Windows
|-- tests/                   # tests de non-regression du kit
|-- CHANGELOG.md
`-- README.md
```

Pour une utilisation normale, ne lancez que `ai-deep-monitor.sh` ou
`AI-Deep-Monitor.cmd`. Les fichiers de `scripts/` sont internes au kit.

## Telechargement

- Depot public:
  [github.com/jimmindev/ai-deep-monitor-client-kit-v2](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2)
- Installateur permanent:
  [github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/latest](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/latest)
- Linux:
  [ai-deep-monitor-client-kit-v2.tar.gz](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest/ai-deep-monitor-client-kit-v2.tar.gz)
- Windows:
  [ai-deep-monitor-client-kit-v2.zip](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest/ai-deep-monitor-client-kit-v2.zip)

Les deux archives utilisent toujours le meme dossier racine
`ai-deep-monitor-client-kit-v2`. Elles ne dispersent pas leurs fichiers dans le
dossier courant et une mise a jour ne cree aucun dossier versionne.

L'action **Mettre a jour** actualise maintenant les deux couches du client:

- elle telecharge la release permanente `latest`, verifie sa somme SHA256 et
  remplace les installateurs, scripts, fichiers Compose, documentation et
  agent terminal locaux;
- elle poursuit ensuite avec la sauvegarde et la mise a jour des images Docker
  de l'application.

Elle peut donc etre relancee meme lorsque l'application est deja a jour pour
resynchroniser les fichiers d'installation. Les clients possedant encore un
ancien updater doivent telecharger et extraire une fois la nouvelle archive;
les actualisations suivantes deviennent automatiques.

Si une ancienne installation ne peut plus vÃ©rifier les mises Ã  jour Ã  cause dâ€™un
jeton GHCR expirÃ©, consultez [la rÃ©cupÃ©ration de lâ€™accÃ¨s aux mises Ã  jour](docs/update-access-recovery.md).
Lâ€™outil du kit extrait rÃ©pare cet accÃ¨s sans exiger une nouvelle version de lâ€™API.

Si l'agent hÃ´te est encore en version 3.6.0, utilisez **Mettre a jour** dans
le menu du dernier kit telecharge. Cette action installe l'agent **3.6.3**
avant de preparer la base, puis redemarre l'application. Un ancien agent deja
en execution ne se remplace pas par une simple actualisation des images
Docker depuis l'application. Les mises a jour suivantes depuis l'application
utilisent alors le nouveau suivi de migration.

Le depot peut aussi etre clone sans authentification:

```bash
git clone https://github.com/jimmindev/ai-deep-monitor-client-kit-v2.git
cd ai-deep-monitor-client-kit-v2
```

Le depot du kit est public, mais les images Docker de l'application restent
privees. L'installateur demandera donc un utilisateur GitHub et un token
autorise a lire les packages GHCR.

## Systemes pris en charge

- Windows 10/11 et Windows Server x64 avec PowerShell 5.1 ou plus recent
- Ubuntu, Debian et Linux Mint
- Fedora, RHEL, Rocky Linux, AlmaLinux et CentOS
- Linux `amd64` (`x86_64`)
- Linux `arm64` (`aarch64`), notamment NVIDIA Jetson Nano

Toutes les images du stack sont des images Linux multiarchitectures. Sous
Windows, Docker Desktop doit donc fonctionner en mode **Linux containers**.
Le kit lit la plateforme du moteur Docker et selectionne automatiquement:

| Environnement | Plateforme Docker |
| --- | --- |
| Windows x64 avec Docker Desktop Linux containers | `linux/amd64` |
| Linux x86_64 | `linux/amd64` |
| Linux ARM64 / NVIDIA Jetson | `linux/arm64` |

Un moteur Docker en mode Windows containers ou une architecture non prise en
charge est bloque avant le telechargement des images, avec un diagnostic clair.
Le runtime du chatbot est ensuite choisi et teste dans Docker:

| Machine detectee | Profil llama.cpp | Comportement |
| --- | --- | --- |
| Windows/Linux avec GPU NVIDIA compatible | `nvidia` | CUDA prioritaire, toutes les couches sur le GPU |
| NVIDIA Jetson | `jetson` | runtime NVIDIA JetPack et image CUDA compatible |
| Machine sans GPU, ou GPU Docker incompatible | `cpu` | image CPU multiarchitecture, sans exigence NVIDIA |

L'acceleration automatique concerne les GPU NVIDIA/CUDA. Une machine equipee
uniquement d'un GPU AMD ou Intel utilise actuellement le profil CPU.

Sur un PC NVIDIA x64, le kit teste d'abord l'image CUDA officielle. Sur Jetson,
il ne telecharge pas cette image generique: il construit directement une image
llama.cpp locale avec la version CUDA de JetPack et le compute capability
detectes. Une image personnalisee configuree par l'administrateur ou une image
locale deja construite est toutefois validee et reutilisee. Si la construction
n'est pas possible, le mode automatique revient proprement sur CPU. Le modele
GGUF reste conserve dans un volume Docker entre les mises a jour.

Pour une nouvelle installation comme pour une reparation, les ports sont
valides avant le lancement. Le site utilise `80`, puis `8080`, puis le prochain
port libre. L'API utilise `8000`, puis `8001`, puis le prochain port libre. Un
port deja publie par la meme installation est conserve; un port appartenant a
un autre service est remplace et le fichier `.env` est actualise.

## Prerequis

- Acces Internet pendant l'installation
- Token GitHub autorise a lire les packages prives `ghcr.io`
- Droits administrateur Windows, ou `root`/`sudo` sous Linux
- GPU NVIDIA facultatif. Pour CUDA: pilote NVIDIA fonctionnel et prise en
  charge GPU par Docker Desktop/WSL2 ou NVIDIA Container Toolkit.
- Espace disque suffisant pour MySQL, les images et le modele GGUF llama.cpp

Sur Jetson, JetPack fournit le pilote CUDA. Le kit detecte Jetson, la version
CUDA et l'architecture GPU (Nano, TX2, Xavier ou Orin), puis valide l'image
depuis le conteneur. Les bases CUDA connues de 11.4 a 13.0 sont prises en
charge; une base personnalisee peut etre definie pour une autre version. La
compilation utilise quatre taches par defaut afin de rester stable sur les
machines a memoire partagee. `LLAMA_CPP_CUDA_BUILD_JOBS=2` permet de reduire la
pression memoire; une valeur superieure peut accelerer une machine suffisamment
dotee.

Sur le Jetson Orin de validation, une installation integralement neuve (aucune
image, aucun volume et aucun cache Docker) a pris environ **73 minutes**. Le
detail observe est de 19 min 31 s pour recuperer et extraire la base CUDA,
5 min 30 s pour ses dependances, 30 min 57 s pour compiler llama.cpp, puis
environ 17 minutes pour finaliser les images, initialiser MySQL, telecharger et
charger le modele et demarrer les services. Le debit Internet et surtout les
performances du stockage peuvent faire varier fortement ce resultat. Une mise
a jour normale reutilise l'image CUDA locale et le cache du modele, et reste
donc nettement plus courte.

Le profil detecte est enregistre dans `.env` et conserve pendant les mises a
jour. Pour imposer ou reevaluer un choix:

```bash
./update-client.sh --llama-profile cpu
./update-client.sh --redetect-llama-runtime
./update-client.sh --llama-profile nvidia --require-gpu
```

Sous Windows, les options equivalentes sont `-LlamaProfile cpu|nvidia|auto`,
`-RedetectLlamaRuntime` et `-RequireGpu`.

Docker est verifie automatiquement. S'il est absent:

- Windows: Docker Desktop est installe avec `winget`
- Linux: Docker Engine et Compose v2 sont installes depuis le depot officiel
  Docker de la distribution

## Terminal hote protege

Le kit installe aussi l'agent local necessaire au menu **Serveur > Terminal**.
Il s'execute avec des droits standard, sans port reseau supplementaire, et ne
recoit jamais le mot de passe AI Deep Monitor. Les commandes autorisees sont
controlees par l'API puis une seconde fois par l'agent hote.

- Windows: tache planifiee a droits limites, avec repli sur le demarrage
  utilisateur si la creation de la tache n'est pas autorisee.
- Linux et Jetson: service systemd non-root, sans capacite Linux et avec un
  systeme de fichiers protege.
- Python 3 est installe automatiquement si la machine ne le fournit pas deja.
- Les sauvegardes de securite creees par la mise a jour integree restent dans
  l'espace prive de l'agent; elles ne necessitent aucun droit d'ecriture dans
  le dossier personnel protege par systemd.

Une desinstallation partielle conserve l'agent pour permettre une reparation
rapide. Une desinstallation complete le retire avec l'application.

## Installation Linux

Telecharger puis extraire l'archive:

```bash
mkdir -p ~/aidp
cd ~/aidp
curl -fL \
  -o ai-deep-monitor-client-kit-v2.tar.gz \
  https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest/ai-deep-monitor-client-kit-v2.tar.gz
tar -xzf ai-deep-monitor-client-kit-v2.tar.gz
cd ai-deep-monitor-client-kit-v2
```

Lancer ensuite l'outil unique:

```bash
chmod +x ./*.sh
./ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2"
```

Le menu affiche un numero devant chaque action. Saisissez ce numero puis
validez avec `Entree`; `0` quitte ou revient au menu precedent. Le menu reste
ouvert apres chaque action, y compris lorsqu'une commande affiche une erreur.
Le dossier d'installation par defaut est `~/ai-deep-monitor-v2`.

Dans le gestionnaire de sauvegardes, **Supprimer une selection** affiche les
archives avec leur numero et leur taille. Saisissez un ou plusieurs numeros,
par exemple `1,3,5-7`, puis validez avec `Entree`. Une confirmation explicite
reste obligatoire avant la suppression.

Installation personnalisee:

```bash
./ai-deep-monitor.sh --install-dir /opt/ai-deep-monitor-v2
```

L'utilisation de `/opt` demande que le dossier soit accessible en ecriture.
Le dossier utilisateur par defaut reste le choix le plus simple.

## Installation Windows

Telecharger et extraire l'archive ZIP depuis la
[derniere release](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/latest),
puis double-cliquer sur `AI-Deep-Monitor.cmd`. Le menu s'ouvre directement.
PowerShell reste disponible si les doubles-clics sont bloques:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\ai-deep-monitor.ps1
```

Le menu affiche un numero devant chaque action. Saisissez ce numero puis
validez avec `Entree`; `0` quitte ou revient au menu precedent. Il revient
automatiquement apres chaque action. Le dossier par defaut est
`C:\ai-deep-monitor-v2`.

Le gestionnaire de sauvegardes Windows utilise la meme selection numerique:
les archives peuvent etre choisies par numeros ou plages, par exemple
`1,3,5-7`.

Pour un chemin personnalise:

```powershell
.\ai-deep-monitor.ps1 -InstallDir "D:\AI-Deep-Monitor"
```

## Acces

Avec les ports par defaut:

```text
Application: http://localhost
API health : http://localhost:8000/health
```

Les ports retenus sont enregistres dans le fichier `.env` de l'installation.
La plateforme detectee y est egalement conservee dans `DOCKER_PLATFORM`.

## Reprise d'une installation

L'installateur conserve un `.env` existant et reutilise les volumes Docker.
S'il detecte des volumes de donnees sans leur ancien `.env`, il s'arrete pour
eviter de rendre la base MySQL inaccessible avec de nouveaux secrets.

Ne supprimez jamais `.env` sans sauvegarde.

## Outil unique Linux et Windows

Le meme point d'entree pilote toute l'installation:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2"
```

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1
```

Il est aussi utilisable sans menu:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" status
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" logs
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backup
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backups list
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" update
```

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command status
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command logs
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backup
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backups -BackupAction List
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command update
```

La verification est automatique, mais l'installation de la mise a jour reste
manuelle. Le script de mise a jour cree une sauvegarde avant tout changement.

## Verification et mise a jour

Sur la machine du kit, utilisez le compte qui a fait l’installation. Depuis un Mac connecté en SSH à Ubuntu, utilisez le bloc Linux dans la session SSH. Chaque kit se met à jour séparément. Attendez la fin de toute opération lancée depuis le panneau web. La clé GHCR en lecture déjà configurée est réutilisée.

Démarrez Docker. Le script actualise les outils et vérifie les images signées. Prévoyez une interruption pendant la sauvegarde et le redémarrage. Vérifiez la version dans le menu du compte après reconnexion.

### Linux, Raspberry Pi OS et Jetson

Si le menu a installé la V2 dans l’ancien dossier, remplacez uniquement la première ligne par `kit="$HOME/ai-deep-monitor"`. Gardez le contrôle de l’image pour protéger la V1.

~~~bash
kit="$HOME/ai-deep-monitor-v2"
if grep -q 'ai-deep-monitor-v2-api:' "$kit/docker-compose.release.yml"; then
  bash "$kit/ai-deep-monitor.sh" --install-dir "$kit" update &&
  bash "$kit/ai-deep-monitor.sh" --install-dir "$kit" status
else
  echo "V2 introuvable dans $kit. Aucune mise à jour lancée."
fi
~~~

### Windows PowerShell

~~~powershell
$kit = 'C:\ai-deep-monitor-v2'
if (Select-String -LiteralPath "$kit\docker-compose.release.yml" -SimpleMatch 'ai-deep-monitor-v2-api:' -Quiet -ErrorAction Stop) {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$kit\ai-deep-monitor.ps1" -InstallDir $kit -Command update
    if ($LASTEXITCODE -eq 0) {
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$kit\ai-deep-monitor.ps1" -InstallDir $kit -Command status
    }
} else {
    Write-Warning "V2 introuvable. Aucune mise à jour lancée."
}
~~~

### Depuis un Mac

Le Client Kit V2 cible Windows et Linux. Pour une V2 hébergée dans une VM Linux sur Mac, ouvrez le terminal de la VM et utilisez le bloc Linux. Vous pouvez aussi lancer la mise à jour dans la maintenance web de la V2.

La mise a jour conserve les comptes, les volumes MySQL, les donnees
applicatives et les ports de l'installation existante.
AprÃ¨s le tÃ©lÃ©chargement, le Client Kit vÃ©rifie avec Cosign les signatures des
deux images, avant toute migration ou redÃ©marrage. La vÃ©rification utilise les
identifiants GHCR en lecture seule dÃ©jÃ  enregistrÃ©s dans `.env`. Un Ã©chec
interrompt la mise Ã  jour et conserve la version prÃ©cÃ©dente. Les versions
jusqu'Ã  v0.1.50 conservent leur identitÃ© GitHub Actions ; Ã  partir de
v0.1.51, seule l'identitÃ© locale Ã©pinglÃ©e dans `signing-policy.json` est acceptÃ©e.

### Accès Claude Code depuis le réseau local

Avec V2.0.16, relancez la commande de mise à jour ci-dessus depuis l'hôte
Deep Monitor, même si V2.0.16 est déjà installée. Le Client Kit récupère la
nouvelle configuration et active HTTPS lorsqu'il détecte une adresse IPv4
privée sur l'interface réseau par défaut. Il affiche l'adresse HTTPS et
choisit le port 5443 ou un port disponible. L'adresse HTTP habituelle
reste disponible.

Dans **Assistant IA → Réglages → Claude Code**, créez un jeton de lecture.
Copiez le **Code de lecture HTTPS** dans **Données du datacenter** sur le
kit Claude, puis utilisez **Tester la connexion**. Le poste du kit doit
pouvoir joindre le port HTTPS affiché.

Si l'hôte a plusieurs interfaces ou change d'adresse, renseignez
`AI_MONITOR_TLS_ADVERTISE_HOST` dans le fichier `.env` avec l'adresse
joignable depuis le kit Claude, puis relancez la mise à jour.
`FRONTEND_HTTPS_BIND` permet de limiter l'interface d'écoute.
Le certificat local est conservé dans le volume Docker
`client_frontend_tls` et le code de lecture inclut le certificat dont
le kit a besoin.

## Sauvegarde

Linux:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backup
```

Windows:

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backup
```

La sauvegarde contient MySQL, les donnees API, les MIB importees et les
sauvegardes applicatives. Le cache du modele llama.cpp n'est pas inclus et
sera retelcharge si necessaire.

Les mises a jour normales et les desinstallations completes creent aussi une
sauvegarde de securite. Ces archives externes sont conservees jusqu'a une
action explicite de l'utilisateur.

Pour les lister, conserver uniquement les cinq plus recentes ou toutes les
supprimer:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backups list
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backups prune 5
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" backups delete-all
```

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backups -BackupAction List
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backups -BackupAction Prune -KeepBackups 5
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command backups -BackupAction DeleteAll
```

La suppression totale exige une confirmation renforcee. Le guide detaille
quand une archive est creee et la politique de retention recommandee.

## Restauration

Linux:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" restore \
  /mnt/nas/sauvegardes/ai-deep-monitor-v0.1.48-DATE.tar.gz
```

Windows:

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command restore
```

Linux accepte les sauvegardes `.tar.gz` du kit Linux et les archives `.zip`
produites sous Windows.

## Desinstallation

Partielle, en conservant les volumes et les fichiers:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" uninstall
```

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command uninstall
```

Complete, avec sauvegarde automatique avant suppression:

```bash
~/ai-deep-monitor-v2/ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" purge
```

```powershell
C:\ai-deep-monitor-v2\ai-deep-monitor.ps1 -Command purge
```

La commande `purge` exige la saisie de `SUPPRIMER`, cree une sauvegarde hors
du dossier d'installation, puis retire les conteneurs, les volumes MySQL et
applicatifs, les images Docker du stack et les fichiers d'installation.

## Diagnostic

Linux:

```bash
cd ~/ai-deep-monitor-v2
docker compose --env-file .env -f docker-compose.release.yml ps
docker compose --env-file .env -f docker-compose.release.yml logs --tail=200
```

Windows:

```powershell
cd C:\ai-deep-monitor-v2
docker compose --env-file .env -f docker-compose.release.yml ps
docker compose --env-file .env -f docker-compose.release.yml logs --tail=200
```

## Securite

- Les sources applicatives ne sont pas livrees au client.
- Les images API et frontend restent dans un registre prive.
- Une installation ou reparation reelle demande toujours un utilisateur GitHub
  et un token valide. Le mode sans connexion est reserve aux tests `--no-start`.
- Le token est verifie sur les deux images privees avant tout telechargement.
- Les secrets sont generes localement et enregistres dans `.env`.
- Sous Linux, `.env` et les sauvegardes sont proteges avec le mode `600`.
- Sous Windows, l'acces a `.env` et a sa sauvegarde de mise a jour est limite au
  compte courant, au systeme et aux administrateurs.
- Le token GitHub sert uniquement a lire les images et les versions privees.
- La restauration refuse les archives contenant des chemins dangereux.

## Validation des licences

Docker utilise par defaut l'autorite `https://83.228.243.229/licences`
et sa cle publique Ed25519 epinglee. La premiere activation d'une cle CD
necessite Internet ; les licences deja activees restent utilisables hors ligne.
Les variables `LICENSE_VALIDATION_URL` (adresse de base, sans endpoint)
et `LICENSE_PUBLIC_KEYS` dans `.env` permettent de configurer une autre autorite.
Aucun jeton administrateur ou cle privee n'est distribue dans le kit.

HTTPS est essaye a chaque activation. Si la connexion HTTPS echoue (y compris
un certificat invalide), un repli HTTP est autorise. Les refus de licence et
les erreurs de lecture/ecriture ne declenchent aucun repli. Pour imposer
HTTPS seul, definir `LICENSE_VALIDATION_ALLOW_HTTP_FALLBACK=false` dans `.env`.
Ce comportement est inclus dans les images applicatives 0.1.26 corrigees.

Une mise a jour depuis le menu rafraichit les images meme si la version
installee est deja 0.1.26, afin de recuperer les correctifs publies sous ce
numero. La sauvegarde et la preparation MySQL restent executees.

## Reverse proxy /aideepmonitor/

Voir `docs/reverse-proxy-subpath.md`. Le snippet sert directement le frontend Docker courant au lieu d une copie statique. Appliquer une fois `sudo bash deploy/nginx/install-aideepmonitor.sh` apres la mise a jour v0.1.175. Les mises a jour suivantes ne demandent aucune copie de fichiers.
