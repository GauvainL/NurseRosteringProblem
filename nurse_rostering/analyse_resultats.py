"""Synthèse par instance et comparaison appariée ; graphiques facultatifs."""
import argparse
import csv
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from statistics import mean, median, stdev


LigneCSV = dict[str, str]
LigneSynthese = dict[str, str | int | float]


def lire_csv(chemin: str | Path) -> list[LigneCSV]:
    with Path(chemin).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def ecrire_csv(chemin: str | Path, champs: Sequence[str], lignes: Iterable[LigneSynthese]) -> None:
    with Path(chemin).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=champs)
        writer.writeheader(); writer.writerows(lignes)


def synthetiser(lignes: Iterable[LigneCSV]) -> tuple[list[LigneSynthese], list[LigneSynthese]]:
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
        ligne = dict(instance=instance, algorithme=algo, executions=len(rs), succes=len(ok), echecs=len(rs)-len(ok))
        if ok:
            couts = [int(r['cout_final']) for r in ok]
            ligne.update(minimum=min(couts), maximum=max(couts), moyenne=mean(couts), mediane=median(couts),
                         ecart_type=stdev(couts) if len(couts)>1 else '',
                         amelioration_moyenne_pct=mean(float(r['amelioration_pct']) for r in ok),
                         temps_median_s=median(float(r['recherche_s']) for r in ok),
                         propositions_medianes=median(int(r['propositions']) for r in ok))
        synthese.append(ligne)
    comparaisons = []
    for (instance, graine), paire in paires.items():
        if not {'vns','tabou'} <= paire.keys():
            continue
        v, t = paire['vns'], paire['tabou']
        if (v['sha256'] != t['sha256'] or v['cout_initial'] != t['cout_initial']
                or v.get('sha256_initiale') != t.get('sha256_initiale')):
            raise ValueError(f'Conditions initiales différentes : {instance}, {graine}')
        a, b = int(v['cout_final']), int(t['cout_final'])
        comparaisons.append(dict(instance=instance, graine=graine, cout_initial=int(v['cout_initial']),
                                 cout_vns=a, cout_tabou=b, delta_vns_moins_tabou=a-b,
                                 gagnant='vns' if a<b else 'tabou' if b<a else 'egalite'))
    return synthese, comparaisons


CHAMPS_SYNTHESE = ('instance','algorithme','executions','succes','echecs','minimum','maximum','moyenne',
                  'mediane','ecart_type','amelioration_moyenne_pct','temps_median_s','propositions_medianes')
CHAMPS_PAIRES = ('instance','graine','cout_initial','cout_vns','cout_tabou','delta_vns_moins_tabou','gagnant')


CHAMPS_HYBRIDES = ('instance', 'graine', 'reference', 'cout_initial', 'cout_reference',
                    'cout_hybride', 'delta_hybride_moins_reference', 'gagnant')


def comparer_hybride(lignes: Iterable[LigneCSV]) -> list[LigneSynthese]:
    """Comparaisons appariées avec chaque méthode classique, sans changer l'ancien CSV."""
    groupes = defaultdict(dict)
    for r in lignes:
        if r['statut'] == 'ok':
            groupes[r['instance'], r['graine']][r['algorithme']] = r
    comparaisons = []
    for (instance, graine), groupe in groupes.items():
        if 'hybride' not in groupe:
            continue
        h = groupe['hybride']
        for algo in ('vns', 'tabou'):
            if algo not in groupe:
                continue
            r = groupe[algo]
            if any(h.get(c) != r.get(c) for c in ('sha256', 'sha256_initiale', 'cout_initial')):
                raise ValueError(f'Conditions initiales différentes : {instance}, {graine}')
            a, b = int(h['cout_final']), int(r['cout_final'])
            comparaisons.append(dict(instance=instance, graine=graine, reference=algo,
                                      cout_initial=int(h['cout_initial']), cout_reference=b,
                                      cout_hybride=a, delta_hybride_moins_reference=a-b,
                                      gagnant='hybride' if a<b else algo if b<a else 'egalite'))
    return comparaisons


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
        for algo in ('vns','tabou','hybride'):
            valeurs = {r['instance']:r['amelioration_moyenne_pct'] for r in synthese
                       if r['algorithme']==algo and r['succes']}
            if valeurs:
                ax.plot(instances, [valeurs.get(i,float('nan')) for i in instances], marker='o', label=algo)
        ax.set_ylabel('Amélioration moyenne (%)'); ax.set_title('Amélioration relative au planning initial')
        ax.tick_params(axis='x', labelrotation=60); ax.legend(); fig.tight_layout()
        fig.savefig(sortie/'ameliorations.png', dpi=160); plt.close(fig)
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
            couleurs = {}; legendes = set()
            for r in rs:
                algo = r['algorithme']; points = series[instance,algo,r['graine']]
                if not points:
                    continue
                x = [0]+[p[indice] for p in points]+[max(float(r[fin]),points[-1][indice])]
                y = [points[0][2]]+[p[2] for p in points]+[points[-1][2]]
                opts = {'color':couleurs[algo]} if algo in couleurs else {}
                trace, = ax.step(x,y,where='post',alpha=.65,label=algo if algo not in legendes else '_nolegend_',**opts)
                couleurs[algo] = trace.get_color(); legendes.add(algo)
            ax.set_xlabel(axe); ax.set_ylabel('Meilleur coût'); ax.set_title(instance+' — convergence')
            if legendes: ax.legend()
            fig.tight_layout(); fig.savefig(sortie/f'{instance}_{nom}.png',dpi=150); plt.close(fig)


def analyser(
    dossier: str | Path, sortie: str | Path | None = None, *, tracer: bool = False
) -> tuple[list[LigneSynthese], list[LigneSynthese]]:
    dossier = Path(dossier)
    lignes = lire_csv(dossier/'resultats.csv')
    synthese, paires = synthetiser(lignes)
    hybrides = comparer_hybride(lignes)
    sortie = Path(sortie) if sortie else dossier/'analyse'
    sortie.mkdir(parents=True, exist_ok=False)
    ecrire_csv(sortie/'synthese.csv', CHAMPS_SYNTHESE, synthese)
    ecrire_csv(sortie/'comparaisons_appariees.csv', CHAMPS_PAIRES, paires)
    comptes = defaultdict(int)
    for p in paires: comptes[p['gagnant']] += 1
    # Le manifeste permet de détecter aussi les exécutions jamais commencées.
    manifeste = dossier/'configuration.json'
    if manifeste.is_file():
        config = json.loads(manifeste.read_text(encoding='utf-8'))
        combinaisons = {(Path(i).stem, str(g), a) for i in config['instances']
                        for g in config['graines'] for a in config['algorithmes']}
        enregistrees = {(r['instance'],r['graine'],r['algorithme']) for r in lignes}
        if enregistrees - combinaisons:
            raise ValueError('Résultats absents du manifeste de campagne')
        attendues = len({(i,g) for i,g,a in combinaisons}) if {'vns','tabou'} <= set(config['algorithmes']) else 0
        manquantes = len(combinaisons-enregistrees)
    else:
        attendues = len({(r['instance'],r['graine']) for r in lignes})
        manquantes = None
    texte = (f'Exécutions enregistrées : {len(lignes)}\n'
             f'Exécutions non enregistrées : {manquantes if manquantes is not None else "inconnu"}\n'
             f'Échecs : {sum(r["statut"]!="ok" for r in lignes)}\n'
             f'Paires complètes : {len(paires)}/{attendues}\n'
             f'Victoires VNS : {comptes["vns"]}\nVictoires tabou : {comptes["tabou"]}\n'
             f'Égalités : {comptes["egalite"]}\n'
             'Les paires incomplètes sont exclues des comparaisons. Les coûts bruts ne sont pas agrégés entre instances.\n')
    (sortie/'bilan.txt').write_text(texte, encoding='utf-8')
    if any(r['algorithme'] == 'hybride' for r in lignes):
        ecrire_csv(sortie/'comparaisons_hybrides.csv', CHAMPS_HYBRIDES, hybrides)
        for algo in ('vns', 'tabou'):
            rs = [r for r in hybrides if r['reference'] == algo]
            if rs:
                victoires = sum(r['gagnant'] == 'hybride' for r in rs)
                egalites = sum(r['gagnant'] == 'egalite' for r in rs)
                texte += (f'Hybride vs {algo} : {len(rs)} paires complètes, '
                          f'{victoires} victoires, {len(rs)-victoires-egalites} défaites, '
                          f'{egalites} égalités\n')
        (sortie/'bilan.txt').write_text(texte, encoding='utf-8')
    print(texte)
    if tracer:
        graphiques(sortie,lignes,lire_csv(dossier/'convergence.csv'),synthese)
    return synthese,paires


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dossier', type=Path)
    parser.add_argument('--sortie', type=Path)
    parser.add_argument('--graphiques', action='store_true')
    args = parser.parse_args(argv)
    try:
        analyser(args.dossier,args.sortie,tracer=args.graphiques)
    except (OSError,ValueError,ImportError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
