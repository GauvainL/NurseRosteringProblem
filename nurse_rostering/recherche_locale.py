"""Descente à voisinages variables et évaluation incrémentale."""
from collections.abc import Iterable, Sequence
from random import Random

from .evaluation import EtatRecherche
from .metaheuristiques import voisinages as familles_standard
from .objets import Modele, Solution
from .suivi_recherche import ControleRecherche, StatistiquesRecherche
from .voisinages import FamilleVoisinage, GenerateurVoisinage

Voisinage = FamilleVoisinage | GenerateurVoisinage

# Compatibilité de la VND autonome historique. La VNS utilise toutes les familles.
VOISINAGES = familles_standard()[:3]


def descente(etat: EtatRecherche, familles: Sequence[Voisinage], controle: ControleRecherche,
             max_evaluations: int | None = None, *, rng: Random | None = None) -> str:
    """Modifie un état privé ; chaque proposition brute des familles intégrées compte.

    Les générateurs externes historiques restent acceptés : leur travail interne
    avant un yield n'est pas contrôlable par le moteur.
    """
    k = evaluations = 0
    while k < len(familles) and etat.cout != 0 and not controle.arrete():
        if max_evaluations is not None and evaluations >= max_evaluations:
            return 'budget_local'
        famille = familles[k]
        propositions = (famille.propositions(etat.solution, etat.modele, rng)
                        if isinstance(famille, FamilleVoisinage)
                        else famille(etat.solution, etat.modele))
        it = iter(propositions)
        while True:
            if max_evaluations is not None and evaluations >= max_evaluations:
                return 'budget_local'
            if controle.arrete():
                return 'budget_global'
            try:
                mouvement = next(it)
            except StopIteration:
                k += 1
                break
            if not controle.proposer():
                return 'budget_global'
            if mouvement is None:
                controle.stats.nuls_ou_doublons += 1
                continue
            cout = controle.evaluer(etat, mouvement)
            if cout is None:
                continue
            evaluations += 1
            if cout < etat.cout:
                etat.accepter(mouvement)
                controle.observer(etat.cout)
                k = 0
                break
    return 'optimum_local' if k == len(familles) else 'budget_global'


def recherche_locale(solution: Solution, modele: Modele, voisinages: Iterable[Voisinage] = VOISINAGES,
                     max_evaluations: int | None = None, *, max_propositions: int | None = None,
                     duree_max: float | None = None, statistiques: StatistiquesRecherche | None = None,
                     graine: int | None = None) -> Solution:
    """Première amélioration stricte ; ordre fixe sans graine, permuté sinon.

    max_evaluations compte les voisins faisables. max_propositions compte aussi
    les propositions nulles et infaisables. Le délai reste coopératif.
    """
    if max_evaluations is not None and max_evaluations < 0:
        raise ValueError('Budget négatif')
    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    etat = EtatRecherche(solution, modele)
    controle.initialiser(etat.cout)
    raison = descente(etat, tuple(voisinages), controle, max_evaluations,
                      rng=Random(graine) if graine is not None else None)
    controle.terminer(etat.cout, raison)
    return etat.solution
