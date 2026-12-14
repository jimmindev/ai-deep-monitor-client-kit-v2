# Client Kit V2 · v2.0.15

[Installation](#installation) · [Mise à jour](#mise-à-jour)

Utilisez le compte associé à votre clé GitHub V1/V2 avec le droit **read:packages** et l’accès au paquet privé. Collez la clé uniquement à l’invite masquée. Si vous travaillez en SSH, choisissez les commandes du système distant. Une installation existante peut passer directement à **Mise à jour**.

## Installation

Démarrez Docker avec Compose v2 en mode conteneurs Linux. Utilisez un dossier neuf pour le téléchargement. Sur Mac, installez la V2 dans une VM Linux et exécutez le bloc Linux dans cette VM. Pour une installation existante, passez directement à la mise à jour.

### Linux, Raspberry Pi OS 64 bits et Jetson

~~~bash
(
  set -e
  base=https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest
  cd "$(mktemp -d)"
  curl -fsSLO "$base/ai-deep-monitor-client-kit-v2.tar.gz"
  curl -fsSLO "$base/ai-deep-monitor-client-kit-v2-SHA256.txt"
  sha256sum --ignore-missing -c ai-deep-monitor-client-kit-v2-SHA256.txt
  tar -xzf ai-deep-monitor-client-kit-v2.tar.gz
  cd ai-deep-monitor-client-kit-v2
  bash ai-deep-monitor.sh --install-dir "$HOME/ai-deep-monitor-v2" install
)
~~~

### Windows PowerShell

~~~powershell
& {
    $ErrorActionPreference = 'Stop'
    $base = 'https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/releases/download/latest'
    $dir = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
    $zip = Join-Path $dir.FullName 'ai-deep-monitor-client-kit-v2.zip'
    Invoke-WebRequest -UseBasicParsing "$base/ai-deep-monitor-client-kit-v2.zip" -OutFile $zip
    $sum = Join-Path $dir.FullName 'SHA256.txt'
    Invoke-WebRequest -UseBasicParsing "$base/ai-deep-monitor-client-kit-v2-SHA256.txt" -OutFile $sum
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash
    if (-not (Select-String -Path $sum -Pattern "^$hash\s+ai-deep-monitor-client-kit-v2\.zip$" -Quiet)) { throw 'Empreinte incorrecte' }
    Expand-Archive -LiteralPath $zip -DestinationPath $dir.FullName
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$($dir.FullName)\ai-deep-monitor-client-kit-v2\ai-deep-monitor.ps1" -InstallDir 'C:\ai-deep-monitor-v2' -Command install
}
~~~

Ouvrez l’adresse indiquée en fin d’installation (port 8182 par défaut). Vérifiez la version dans le menu du compte. Pour la [bibliothèque documentaire](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2/blob/main/docs/import-documents-ollama.md), ouvrez **Sources de l’assistant**. La gestion des documents fonctionne indépendamment du simulateur APC.

## Mise à jour

Dans la maintenance web de la V2, recherchez la mise à jour et confirmez-la. Vérifiez ensuite la version du compte et ouvrez **Sources de l’assistant → Bibliothèque documentaire**. Pour le terminal, utilisez les commandes ci-dessous.

Ne lancez pas la commande en parallèle du panneau web. Pour une installation par défaut, utilisez les blocs suivants avec le même compte système.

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

## Recherche documentaire

Sauvegardez la V2. Mettez à jour le kit Claude vers v1.2.0-dev.18 puis la V2 vers v2.0.15. La migration 75 permet l’indexation automatique des fiches actives. Le kit reçoit le texte des documents pour produire les vecteurs. Vérifiez les autorisations avant la connexion. [Préparer Ollama et tester la recherche multilingue](import-documents-ollama.md).

## Modèle principal et traçabilité

Mettez à jour le kit Claude vers v1.2.0-dev.18 puis la V2 vers v2.0.15. Dans le kit, choisissez un modèle de discussion installé, par exemple `gpt-oss:20b`, puis enregistrez-le comme modèle principal. Dans la V2, sélectionnez **Modèle principal** pour suivre ce réglage. Choisir un modèle précis dans la V2 conserve ce choix sur ce navigateur sans modifier le kit.

Le kit et la V2 répondent aux questions simples sur le modèle en indiquant la sélection, sans lancer de génération. Pour vérifier une exécution réelle, demandez une courte explication puis ouvrez **Traçabilité**. Le modèle utilisé provient du rapport de Claude Code. En l’absence de confirmation, la réponse indique « Modèle non confirmé ». Les réponses antérieures ne sont pas recalculées.
