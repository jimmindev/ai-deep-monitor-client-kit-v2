# Simulateur APC · v1.2.4

[Installation](#installation) · [Mise à jour](#mise-à-jour)

Utilisez le compte associé à votre clé GitHub V1/V2 avec le droit **read:packages** et l’accès au paquet privé. Collez la clé uniquement à l’invite masquée. Si vous travaillez en SSH, choisissez les commandes du système distant. Une installation existante peut passer directement à **Mise à jour**.

## Installation

Démarrez Docker Engine avec Compose v2 ou Docker Desktop en mode conteneurs Linux. Vérifiez que `docker info` et `docker compose version` fonctionnent avec votre compte. Pour migrer depuis v1.2.3 ou une version antérieure, utilisez une fois le [ZIP de migration APC](https://github.com/jimmindev/ai-deep-monitor-kit-apc/releases/download/v1.2.4/Installer-apc.zip) avec un compte GitHub autorisé. Décompressez-le, puis lancez Installer.cmd sous Windows ou `bash install.sh apc` dans le dossier extrait sous Linux et macOS.

Utilisez votre compte habituel sans démarrer le lanceur avec sudo. Sous Windows, préparez WinGet. Sous Linux, utilisez une session systemd utilisateur avec curl et un gestionnaire apt ou dnf. Sur macOS, ouvrez Terminal dans votre session graphique et installez Homebrew si nécessaire.

### Linux et macOS

~~~bash
script=$(mktemp) &&
curl -fsSL 'https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/343efc0a31230f485b091295a153dabc5d2a73b3/scripts/standalone-kit/install.sh' -o "$script" &&
bash "$script" apc
~~~

### Windows PowerShell

~~~powershell
& {
    $script = Join-Path $env:TEMP ("adm-" + [guid]::NewGuid() + ".ps1")
    Invoke-WebRequest -UseBasicParsing -ErrorAction Stop 'https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/343efc0a31230f485b091295a153dabc5d2a73b3/scripts/standalone-kit/install.ps1' -OutFile $script
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -Kit apc
}
~~~

## Mise à jour

Ouvrez l’adresse du panneau indiquée par le lanceur (port 8086 par défaut) sur un réseau de confiance. Dans **Mises à jour**, utilisez le code de maintenance et confirmez la mise à jour. Vérifiez ensuite les appareils virtuels et leurs ports. Cette opération est indépendante de la V2 et de Claude.

Ne lancez pas la commande en parallèle du panneau web. Pour une installation par défaut, utilisez les blocs suivants avec le même compte système.

Ces commandes concernent le service installé par le lanceur GHCR. Sous Windows, le lanceur installe Python 3.12. Si cette version manque, contrôlez les versions avec **py -0**. Si Python 3.10 ou plus récent est disponible, remplacez **py -3.12** par **py -3**. Démarrez Docker. La commande `info` peut afficher des identifiants ou un code de maintenance. Gardez cette sortie privée.

**1. Demander la mise à jour depuis n’importe quel dossier**

Linux et macOS, dans Terminal

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/APC-Kit"
python3 "$kit/kit_service.py" update
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\APC-Kit"
py -3.12 "$kit\kit_service.py" update
~~~

**2. Vérifier le résultat**

« Demande enregistrée » signifie que le service doit encore traiter la demande. Attendez le redémarrage puis vérifiez la version dans **Mises à jour** ou exécutez le bloc correspondant. Si la version reste inchangée, vérifiez le journal, le service et la disponibilité d’une version plus récente.

Linux et macOS

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/APC-Kit"
python3 "$kit/kit_service.py" info
tail -n 20 "$kit/service.log"
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\APC-Kit"
py -3.12 "$kit\kit_service.py" info
Get-Content -LiteralPath "$kit\service.log" -Tail 20
~~~

**3. Revenir en arrière si nécessaire**

Si une version précédente existe, reprenez le premier bloc de votre système et remplacez `update` par `rollback`. Attendez le redémarrage et répétez le contrôle. Si `kit_service.py` est absent, vérifiez le compte et le chemin, puis relancez le lanceur officiel pour installer le service. Conservez les données.
