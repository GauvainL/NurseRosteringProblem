"""Statistiques et comparaisons appariées pour toutes les méthodes."""

import csv
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from itertools import combinations
from pathlib import Path
from statistics import mean, median, stdev

from .execution import ALGORITHMES

LigneCSV = dict[str, str]
LigneSynthese = dict[str, str | int | float]

CHAMPS_SYNTHESE = (
    'instance', 'algorithme', 'executions', 'succes', 'echecs', 'minimum', 'maximum',
    'moyenne', 'mediane', 'ecart_type', 'meilleure_graine', 'meilleure_solution_ros',
    'amelioration_moyenne_pct', 'temps_median_s', 'propositions_medianes',
)
CHAMPS_PAIRES = (
    'instance', 'graine', 'cout_initial', 'algorithme_a', 'algorithme_b',
    'cout_a', 'cout_b', 'delta_a_moins_b', 'gagnant',
)


def lire_csv(chemin: str | Path) -> list[LigneCSV]:
    with Path(chemin).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def ecrire_csv(chemin: str | Path, champs: Sequence[str], lignes: Iterable[LigneSynthese]) -> None:
    with Path(chemin).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=champs)
        writer.writeheader()
        writer.writerows(lignes)


def synthetiser(lignes: Iterable[LigneCSV]) -> tuple[list[LigneSynthese], list[LigneSynthese]]:
    """Une synthèse par instance/méthode ; une comparaison par paire réussie et graine."""
    groupes = defaultdict(list)
    paires = defaultdict(dict)
    vus = set()
    for r in lignes:
        cle = (r['instance'], r['graine'], r['algorithme'])
        if cle in vus:
            raise ValueError(f'Exécution dupliquée : {cle}')
        vus.add(cle)
        groupes[r['instance'], r['algorithme']].append(r)
        if r['statut'] == 'ok':
            paires[cle[:2]][cle[2]] = r

    synthese = []
    for (instance, algo), rs in groupes.items():
        ok = [r for r in rs if r['statut'] == 'ok']
        ligne = dict(instance=instance, algorithme=algo, executions=len(rs),
                     succes=len(ok), echecs=len(rs)-len(ok))
        if ok:
            couts = [int(r['cout_final']) for r in ok]
            meilleur = min(ok, key=lambda r: (int(r['cout_final']), int(r['graine'])))
            ligne.update(
                minimum=min(couts), maximum=max(couts), moyenne=mean(couts),
                mediane=median(couts), ecart_type=stdev(couts) if len(couts) > 1 else '',
                meilleure_graine=int(meilleur['graine']),
                meilleure_solution_ros=meilleur.get('solution_ros', ''),
                amelioration_moyenne_pct=mean(float(r['amelioration_pct']) for r in ok),
                temps_median_s=median(float(r['recherche_s']) for r in ok),
                propositions_medianes=median(int(r['propositions']) for r in ok),
            )
        synthese.append(ligne)

    comparaisons = []
    for (instance, graine), groupe in paires.items():
        for a, b in combinations((algo for algo in ALGORITHMES if algo in groupe), 2):
            r, s = groupe[a], groupe[b]
            if any(r.get(c) != s.get(c) for c in ('sha256', 'sha256_initiale', 'cout_initial')):
                raise ValueError(f'Conditions initiales différentes : {instance}, {graine}')
            ca, cb = int(r['cout_final']), int(s['cout_final'])
            comparaisons.append(dict(
                instance=instance, graine=graine, cout_initial=int(r['cout_initial']),
                algorithme_a=a, algorithme_b=b, cout_a=ca, cout_b=cb,
                delta_a_moins_b=ca-cb, gagnant=a if ca < cb else b if cb < ca else 'egalite',
            ))
    return synthese, comparaisons


def graphiques(
    sortie: Path, lignes: list[LigneCSV], convergence: list[LigneCSV], synthese: list[LigneSynthese]
) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    # Les améliorations relatives permettent de lire plusieurs tailles d’instance.
    instances = sorted({r['instance'] for r in synthese}, key=lambda s: (len(s), s))
    if instances and any(r['succes'] for r in synthese):
        fig, ax = plt.subplots(figsize=(max(8, len(instances)*0.45), 5))
        for algo in ALGORITHMES:
            valeurs = {r['instance']:r['amelioration_moyenne_pct'] for r in synthese
                       if r['algorithme']==algo and r['succes']}
            if valeurs:
                ax.plot(instances, [valeurs.get(i,float('nan')) for i in instances], marker='o', label=algo)
        ax.set_ylabel('Amélioration moyenne (%)')
        ax.set_title('Amélioration relative au planning initial')
        ax.tick_params(axis='x', labelrotation=60)
        ax.legend()
        fig.tight_layout()
        fig.savefig(sortie/'ameliorations.png', dpi=160)
        plt.close(fig)
    series = defaultdict(list)
    for r in convergence:
        series[r['instance'],r['algorithme'],r['graine']].append((float(r['temps_s']),int(r['propositions']),int(r['cout'])))
    ok = [r for r in lignes if r['statut']=='ok']
    for instance in instances:
        rs = [r for r in ok if r['instance']==instance]
        if not rs:
            continue
        # Toutes les graines : une courbe par exécution, sans extrapolation au-delà de l’arrêt.
        for axe, indice, fin, nom in [('Temps (s)',0,'duree_interne_s','temps'),
                                      ('Propositions',1,'propositions','propositions')]:
            fig, ax = plt.subplots(figsize=(8,5))
            couleurs = {}
            legendes = set()
            for r in rs:
                algo = r['algorithme']
                points = series[instance, algo, r['graine']]
                if not points:
                    continue
                x = [0]+[p[indice] for p in points]+[max(float(r[fin]),points[-1][indice])]
                y = [points[0][2]]+[p[2] for p in points]+[points[-1][2]]
                opts = {'color':couleurs[algo]} if algo in couleurs else {}
                trace, = ax.step(x,y,where='post',alpha=.65,label=algo if algo not in legendes else '_nolegend_',**opts)
                couleurs[algo] = trace.get_color()
                legendes.add(algo)
            ax.set_xlabel(axe)
            ax.set_ylabel('Meilleur coût')
            ax.set_title(instance + ' — convergence')
            if legendes:
                ax.legend()
            fig.tight_layout()
            fig.savefig(sortie / f'{instance}_{nom}.png', dpi=150)
            plt.close(fig)


def analyser(
    dossier: str | Path, sortie: str | Path | None = None, *, tracer: bool = False
) -> tuple[list[LigneSynthese], list[LigneSynthese]]:
    dossier = Path(dossier)
    lignes = lire_csv(dossier / 'resultats.csv')
    synthese, paires = synthetiser(lignes)
    # Le manifeste détecte aussi les exécutions jamais commencées.
    manifeste = dossier / 'configuration.json'
    enregistrees = {(r['instance'], r['graine'], r['algorithme']) for r in lignes}
    attendues = defaultdict(int)
    if manifeste.is_file():
        config = json.loads(manifeste.read_text(encoding='utf-8'))
        combinaisons = {(Path(i).stem, str(g), a) for i in config['instances']
                        for g in config['graines'] for a in config['algorithmes']}
        if enregistrees - combinaisons:
            raise ValueError('Résultats absents du manifeste de campagne')
        manquantes = len(combinaisons - enregistrees)
        nb_depart = len({(i, g) for i, g, _ in combinaisons})
        for a, b in combinations((a for a in ALGORITHMES if a in config['algorithmes']), 2):
            attendues[a, b] = nb_depart
    else:
        manquantes = 'inconnu'

    texte = [
        f'Exécutions enregistrées : {len(lignes)}',
        f'Exécutions non enregistrées : {manquantes}',
        f'Échecs : {sum(r["statut"] != "ok" for r in lignes)}',
    ]
    groupes = defaultdict(list)
    for p in paires:
        groupes[p['algorithme_a'], p['algorithme_b']].append(p)
    for a, b in combinations(ALGORITHMES, 2):
        if (a, b) not in attendues and (a, b) not in groupes:
            continue
        rs = groupes[a, b]
        total = attendues.get((a, b), '?')
        va = sum(r['gagnant'] == a for r in rs)
        vb = sum(r['gagnant'] == b for r in rs)
        texte.append(f'{a} / {b} — Paires complètes : {len(rs)}/{total} ; '
                     f'victoires {a} : {va}, {b} : {vb}, égalités : {len(rs)-va-vb}')
    texte.append('Les paires incomplètes sont exclues des comparaisons. '
                 'Les coûts bruts ne sont pas agrégés entre instances.')
    texte = '\n'.join(texte) + '\n'

    sortie = Path(sortie) if sortie else dossier / 'analyse'
    sortie.mkdir(parents=True, exist_ok=False)
    ecrire_csv(sortie / 'synthese.csv', CHAMPS_SYNTHESE, synthese)
    ecrire_csv(sortie / 'comparaisons_appariees.csv', CHAMPS_PAIRES, paires)
    (sortie / 'bilan.txt').write_text(texte, encoding='utf-8')
    print(texte)
    if tracer:
        graphiques(sortie, lignes, lire_csv(dossier / 'convergence.csv'), synthese)
    return synthese, paires
