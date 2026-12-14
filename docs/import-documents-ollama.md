# Importer des documents et des schémas dans la V2

## Mettre à jour les deux composants

1. Sur le panneau HTTPS Claude–Ollama (port 8088), ouvrez **Mises à jour**, cliquez sur **Vérifier**, puis installez **v1.2.0-dev.16** ou une version ultérieure. Confirmez le redémarrage. Sur un service sans ce menu, utilisez la commande de mise à jour du [tutoriel Claude](https://github.com/jimmindev/ai-deep-monitor-kit-claude-ollama/releases/tag/v1.2.0-dev.16).
2. Sur le panneau Claude, téléchargez **qwen3.5:9b** si aucun modèle local de vision n’est installé. La sélection du chat reste indépendante. Le kit cherche un modèle qui annonce la capacité vision et privilégie qwen3.5:9b. Il exclut les modèles signalés comme distants.
3. Depuis la maintenance de la V2, installez **v2.0.13** et vérifiez la version dans le menu du compte. Pour une nouvelle installation, suivez le [guide du Client Kit V2](https://github.com/jimmindev/ai-deep-monitor-client-kit-v2#readme).
4. Si les deux machines ne sont pas encore associées, ouvrez **Connexion à Deep Monitor** dans le panneau Claude. Générez le code HTTPS avec une adresse joignable depuis la V2. Dans **Assistant IA → Réglages → Claude Code**, collez le code et connectez le kit. La V2 utilise cette connexion vers le port 8443. Le jeton de lecture du datacenter sert à l’autre sens de communication. Aucun accès direct au port Ollama 11434 depuis le réseau n’est requis.

## Tester et enregistrer

Avec le droit de gestion de l’assistant, ouvrez **Sources de l’assistant** à l’adresse `/chatbot/knowledge`. Cliquez sur **Importer** et choisissez un document de 32 Mo maximum. Les formats reconnus incluent le texte même sans extension, PDF, DOCX, XLSX, PPTX, OpenDocument et les images courantes comme PNG et JPEG. Les documents protégés doivent être déverrouillés au préalable.

Pour un premier essai, utilisez un schéma simple reliant un onduleur, un PDU et un serveur. Vérifiez le nom du modèle affiché et la description en fin de texte. Corrigez les références, les valeurs et le sens des flèches. Renseignez le contexte, par exemple « À consulter pour l’alimentation du rack A01 ». Cliquez sur **Préparer la fiche**.

Vérifiez le titre, la collection et le **public autorisé** avant de cliquer sur **Enregistrer** ou **Enregistrer toutes les fiches**. Au-delà de 6 000 caractères, les passages sont numérotés et partagent la source, le contexte et les droits. Une erreur annule tout le lot. Après création, chaque fiche se modifie séparément. Réimporter le même fichier crée de nouvelles fiches.

Testez la recherche avec un libellé précis du schéma. Les données documentaires ne constituent pas une mesure en direct. Pour contrôler le moteur de discussion, demandez « Quel modèle utilises-tu ? » et ouvrez **Traçabilité**.

## Gérer un document dans la bibliothèque

Avec un compte administrateur, ouvrez **Sources de l’assistant → Bibliothèque documentaire**. Une ligne regroupe les fiches du même import. Deux imports du même fichier restent indépendants. Les séries anciennes complètes et consécutives sont regroupées lors de la mise à jour. Une série incomplète peut rester répartie sur plusieurs lignes.

- **Œil** — relisez le texte et modifiez la description commune, puis cliquez sur **Enregistrer**.
- **Remplacer et réanalyser** — choisissez à nouveau le fichier original ou sa nouvelle version. Relisez le résultat, cliquez sur **Vérifier le remplacement**, puis confirmez. Le titre et les droits sont conservés. Si le remplacement est refusé, harmonisez les droits, la collection, les dates de validité et l’état des fiches, y compris les fiches retirées.
- **Désactiver** — suspendez l’utilisation des fiches sans les effacer. Réactivez-les après avoir vérifié leurs droits.
- **Mettre à la corbeille** — vérifiez le nombre de fiches et confirmez. Dans **Corbeille des documents**, la restauration laisse le document désactivé. Activez-le pour le rendre à nouveau consultable.
- **Supprimer définitivement** — depuis la corbeille, confirmez uniquement si toutes les fiches doivent disparaître de la base de connaissances. Cette opération ne nettoie pas les sauvegardes, les anciens journaux d’audit ni les réponses déjà enregistrées.

Les compteurs indiquent les pages ou diapositives connues, les fiches, les images décrites et le volume du texte en octets UTF-8. Un tiret indique une valeur indisponible. Le volume exclut les index et les métadonnées. Conservez vos originaux pour les réanalyses.

## Confidentialité et limites

L’OCR français et anglais s’exécute sur la V2. À l’import, avant l’enregistrement, la V2 transmet au moteur de vision les aperçus JPEG de six illustrations ou pages sélectionnées au maximum. Sur une installation client, il s’agit du kit associé. La V2 de développement utilise par défaut Ollama sur l’hôte Docker. La base conserve uniquement le texte validé et les métadonnées. N’importez que des documents autorisés sur les deux postes.

La limite d’extraction est de 1 950 000 caractères, avec un maximum de 2 000 000 après ajout des descriptions. Les pages scannées très nombreuses peuvent dépasser le temps de lecture. En cas d’avertissement de lecture partielle, contrôlez les pages manquantes avant de valider. Si la vision est indisponible, vérifiez la version du kit, la liaison HTTPS et le modèle installé. L’OCR et la saisie manuelle restent disponibles.

