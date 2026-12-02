"""Budget partagé et statistiques de convergence des métaheuristiques."""
from dataclasses import dataclass, field, fields
from math import isfinite
from time import perf_counter


@dataclass
class StatistiquesRecherche:
    propositions: int = 0
    evaluations_faisables: int = 0
    rejets_infaisables: int = 0
    nuls_ou_doublons: int = 0
    iterations: int = 0
    cout_initial: int = 0
    cout_final: int = 0
    duree_secondes: float = 0.0
    arret: str = ''
    # (temps écoulé, propositions consommées, meilleur coût global)
    convergence: list[tuple[float, int, int]] = field(default_factory=list)


    def reinitialiser(self) -> None:
        """Réinitialise les champs, y compris la liste de convergence."""
        vierge = StatistiquesRecherche()
        for champ in fields(vierge):
            setattr(self, champ.name, getattr(vierge, champ.name))


class ControleRecherche:
    def __init__(self, max_propositions=None, duree_max=None, statistiques=None):
        if max_propositions is not None and (not isinstance(max_propositions, int) or max_propositions < 0):
            raise ValueError('Budget de propositions invalide')
        if duree_max is not None and (not isfinite(duree_max) or duree_max < 0):
            raise ValueError('Budget temporel invalide')
        self.max_propositions = max_propositions
        self.duree_max = duree_max
        self.debut = perf_counter()
        self.stats = statistiques if statistiques is not None else StatistiquesRecherche()
        # Un objet de statistiques peut être réutilisé pour une nouvelle exécution.
        self.stats.reinitialiser()

    def temps(self):
        return perf_counter() - self.debut

    def initialiser(self, cout):
        self.stats.cout_initial = cout
        self.stats.cout_final = cout
        self.stats.convergence.append((self.temps(), 0, cout))

    def arrete(self):
        if self.max_propositions is not None and self.stats.propositions >= self.max_propositions:
            return True
        return self.duree_max is not None and self.temps() >= self.duree_max

    def proposer(self):
        if self.arrete():
            return False
        self.stats.propositions += 1
        return True

    def evaluer(self, etat, mouvement):
        cout = etat.evaluer(mouvement)
        if cout is None:
            self.stats.rejets_infaisables += 1
        else:
            self.stats.evaluations_faisables += 1
        return cout

    def observer(self, cout):
        if cout < self.stats.cout_final:
            self.stats.cout_final = cout
            self.stats.convergence.append((self.temps(), self.stats.propositions, cout))

    def terminer(self, cout, raison):
        self.observer(cout)
        self.stats.cout_final = cout
        self.stats.duree_secondes = self.temps()
        if cout == 0:
            raison = 'cout_nul'
        elif self.max_propositions is not None and self.stats.propositions >= self.max_propositions:
            raison = 'budget_propositions'
        elif self.duree_max is not None and self.temps() >= self.duree_max:
            raison = 'budget_temps'
        self.stats.arret = raison
