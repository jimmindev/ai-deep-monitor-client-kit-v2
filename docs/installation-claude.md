# Claude–Ollama · v1.2.0-dev.18

[Installation](#installation) · [Mise à jour](#mise-à-jour)

Utilisez le compte associé à votre clé GitHub V1/V2 avec le droit **read:packages** et l’accès au paquet privé. Collez la clé uniquement à l’invite masquée. Si vous travaillez en SSH, choisissez les commandes du système distant. Une installation existante peut passer directement à **Mise à jour**.

## Installation

Le kit prépare Python, Git, Ollama et Claude Code. Si aucun modèle n’est installé, prévoyez environ 6,6 Go pour qwen3.5:9b. Gardez les identifiants affichés à la fin de l’installation confidentiels.

Utilisez votre compte habituel sans démarrer le lanceur avec sudo. Sous Windows, préparez WinGet. Sous Linux, utilisez une session systemd utilisateur avec curl et un gestionnaire apt ou dnf. Sur macOS, ouvrez Terminal dans votre session graphique et installez Homebrew si nécessaire.

### Linux et macOS

~~~bash
script=$(mktemp) &&
curl -fsSL 'https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/343efc0a31230f485b091295a153dabc5d2a73b3/scripts/standalone-kit/install.sh' -o "$script" &&
bash "$script" claude
~~~

### Windows PowerShell

~~~powershell
& {
    $script = Join-Path $env:TEMP ("adm-" + [guid]::NewGuid() + ".ps1")
    Invoke-WebRequest -UseBasicParsing -ErrorAction Stop 'https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/343efc0a31230f485b091295a153dabc5d2a73b3/scripts/standalone-kit/install.ps1' -OutFile $script
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script -Kit claude
}
~~~

## Mise à jour

Ouvrez le panneau HTTPS du kit sur le port 8088. Dans **Mises à jour**, vérifiez la version et confirmez le redémarrage. Pour les images, installez un modèle local compatible vision tel que qwen3.5:9b. Dans **Connexion à Deep Monitor**, générez le code HTTPS puis collez-le dans **Assistant IA → Réglages → Claude Code** de la V2. Le port 8443 sert à cette API. Le jeton de lecture du datacenter est distinct.

Ne lancez pas la commande en parallèle du panneau web. Pour une installation par défaut, utilisez les blocs suivants avec le même compte système.

Ces commandes concernent le service installé par le lanceur GHCR. Sous Windows, le lanceur installe Python 3.12. Si cette version manque, contrôlez les versions avec **py -0**. Si Python 3.10 ou plus récent est disponible, remplacez **py -3.12** par **py -3**. Vérifiez que le service Ollama est actif. La commande `info` peut afficher des identifiants ou un code de maintenance. Gardez cette sortie privée.

**1. Demander la mise à jour depuis n’importe quel dossier**

Linux et macOS, dans Terminal

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/Claude-Ollama-Kit"
python3 "$kit/kit_service.py" update
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\Claude-Ollama-Kit"
py -3.12 "$kit\kit_service.py" update
~~~

**2. Vérifier le résultat**

« Demande enregistrée » signifie que le service doit encore traiter la demande. Attendez le redémarrage puis vérifiez la version dans **Mises à jour** ou exécutez le bloc correspondant. Si la version reste inchangée, vérifiez le journal, le service et la disponibilité d’une version plus récente.

Linux et macOS

~~~bash
kit="$HOME/.config/AI-Deep-Monitor/Claude-Ollama-Kit"
python3 "$kit/kit_service.py" info
tail -n 20 "$kit/service.log"
~~~

Windows PowerShell

~~~powershell
$kit = "$env:LOCALAPPDATA\AI-Deep-Monitor\Claude-Ollama-Kit"
py -3.12 "$kit\kit_service.py" info
Get-Content -LiteralPath "$kit\service.log" -Tail 20
~~~

**3. Revenir en arrière si nécessaire**

Si une version précédente existe, reprenez le premier bloc de votre système et remplacez `update` par `rollback`. Attendez le redémarrage et répétez le contrôle. Si `kit_service.py` est absent, vérifiez le compte et le chemin, puis relancez le lanceur officiel pour installer le service. Conservez les données.

## Recherche documentaire

Sauvegardez la V2. Mettez à jour le kit Claude vers v1.2.0-dev.18 puis la V2 vers v2.0.16. La migration 75 permet l’indexation automatique des fiches actives. Le kit reçoit le texte des documents pour produire les vecteurs. Vérifiez les autorisations avant la connexion. [Préparer Ollama et tester la recherche multilingue](import-documents-ollama.md).

## Modèle principal et traçabilité

Mettez à jour le kit Claude vers v1.2.0-dev.18 puis la V2 vers v2.0.16. Dans le kit, choisissez un modèle de discussion installé, par exemple `gpt-oss:20b`, puis enregistrez-le comme modèle principal. Dans la V2, sélectionnez **Modèle principal** pour suivre ce réglage. Choisir un modèle précis dans la V2 conserve ce choix sur ce navigateur sans modifier le kit.

Le kit et la V2 répondent aux questions simples sur le modèle en indiquant la sélection, sans lancer de génération. Pour vérifier une exécution réelle, demandez une courte explication puis ouvrez **Traçabilité**. Le modèle utilisé provient du rapport de Claude Code. En l’absence de confirmation, la réponse indique « Modèle non confirmé ». Les réponses antérieures ne sont pas recalculées.
