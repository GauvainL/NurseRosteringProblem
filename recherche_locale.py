"""Descente à voisinages variables et évaluation incrémentale."""
from voisinages import changements_simples, echanges_jour, echanges_bloc
from evaluation import EtatRecherche
from suivi_recherche import ControleRecherche

VOISINAGES = (changements_simples, echanges_jour, echanges_bloc)


def _descente(etat, familles, controle, max_evaluations=None):
    """Modifie un état privé, avec le budget partagé de la métaheuristique."""
    k = evaluations = 0
    while k < len(familles) and etat.cout != 0 and not controle.arrete():
        if max_evaluations is not None and evaluations >= max_evaluations:
            return 'budget_local'
        for mouvement in familles[k](etat.solution, etat.modele):
            if max_evaluations is not None and evaluations >= max_evaluations:
                return 'budget_local'
            if not controle.proposer():
                return 'budget_global'
            cout = controle.evaluer(etat, mouvement)
            if cout is None:
                continue
            evaluations += 1
            if cout < etat.cout:
                etat.accepter(mouvement)
                controle.observer(etat.cout)
                k = 0
                break
        else:
            k += 1
    return 'optimum_local' if k == len(familles) else 'budget_global'


def recherche_locale(solution, modele, voisinages=VOISINAGES, max_evaluations=None,
                     *, max_propositions=None, duree_max=None, statistiques=None):
    """Première amélioration stricte. max_evaluations compte les voisins faisables.

    max_propositions compte aussi les candidats infaisables ; duree_max en secondes.
    Le planning d'entrée reste intact. Le délai est coopératif, non préemptif.
    """
    if max_evaluations is not None and max_evaluations < 0:
        raise ValueError('Budget négatif')
    controle = ControleRecherche(max_propositions, duree_max, statistiques)
    etat = EtatRecherche(solution, modele)
    controle.initialiser(etat.cout)
    raison = _descente(etat, tuple(voisinages), controle, max_evaluations)
    controle.terminer(etat.cout, raison)
    return etat.solution
