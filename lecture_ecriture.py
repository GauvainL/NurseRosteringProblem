import xml.etree.ElementTree as ET
from xml.dom import minidom
import os
import objets


def lire_donnees(file_path: str) -> tuple[objets.Modele, list[str], list[str]]:
    """Lit une instance, puis retourne le modèle et les identifiants originaux.

    Les jours et les postes sont indexés à partir de zéro.
    Les couvertures non renseignées et maxima de postes absents valent zéro,
    conformément à la convention de l'ancien lecteur.
    """
    sections: dict[str, list[str]] = {}
    section = None
    autorisees = {"HORIZON", "SHIFTS", "STAFF", "DAYS_OFF",
                  "SHIFT_ON_REQUESTS", "SHIFT_OFF_REQUESTS", "COVER"}
    with open(file_path, encoding="utf-8-sig") as f:
        for numero, ligne in enumerate(f, 1):
            ligne = ligne.strip()
            if not ligne or ligne.startswith("#"):
                continue
            if ligne.startswith("SECTION_"):
                section = ligne[8:]
                if section not in autorisees or section in sections:
                    raise ValueError(f"Section inconnue ou répétée, ligne {numero}: {section}")
                sections[section] = []
            elif section is None:
                raise ValueError(f"Données hors section, ligne {numero}")
            else:
                sections[section].append(ligne)

    for nom in ("HORIZON", "SHIFTS", "STAFF", "COVER"):
        if nom not in sections:
            raise ValueError(f"Section manquante : {nom}")

    def entier(texte: str) -> int:
        n = int(texte)
        if n < 0:
            raise ValueError(f"Entier négatif interdit : {texte}")
        return n

    def champs(ligne: str, *tailles: int) -> list[str]:
        parts = [p.strip() for p in ligne.split(",")]
        if len(parts) not in tailles:
            raise ValueError(f"Nombre de champs invalide : {ligne}")
        return parts

    def indice(mapping: dict[str, int], nom: str) -> int:
        if nom not in mapping:
            raise ValueError(f"Identifiant inconnu : {nom}")
        return mapping[nom]

    def enregistrer(mapping: dict[str, int], noms: list[str], nom: str) -> None:
        if not nom or nom in mapping:
            raise ValueError(f"Identifiant vide ou dupliqué : {nom}")
        mapping[nom] = len(noms)
        noms.append(nom)

    if len(sections["HORIZON"]) != 1:
        raise ValueError("Horizon invalide")
    h = entier(sections["HORIZON"][0])
    if h == 0 or h % 7:
        raise ValueError("L'horizon doit être un multiple positif de 7")

    def jour(texte: str) -> int:
        j = entier(texte)
        if j >= h:
            raise ValueError(f"Jour hors horizon : {j}")
        return j

    shift_names, staff_names = [], []
    shift_ids, staff_ids = {}, {}
    postes, employes, incompatibilites = [], [], []
    for ligne in sections["SHIFTS"]:
        parts = champs(ligne, 2, 3)
        nom, duree = parts[:2]
        enregistrer(shift_ids, shift_names, nom)
        d = entier(duree)
        if d == 0:
            raise ValueError("Durée de poste nulle")
        incompatibilites.append(parts[2].split("|") if len(parts) == 3 and parts[2] else [])
        postes.append(objets.Poste(d, [], [0]*h, [0]*h, [0]*h))
    if not postes:
        raise ValueError("Aucun poste")
    for poste, noms in zip(postes, incompatibilites):
        poste.I = [indice(shift_ids, nom.strip()) for nom in noms]

    for ligne in sections["STAFF"]:
        nom, maxima, t_max, t_min, c_max, c_min, r_min, w_max = champs(ligne, 8)
        enregistrer(staff_ids, staff_names, nom)
        m_max_p = [0]*len(postes)
        vus = set()
        for item in maxima.split("|") if maxima else []:
            nom_p, val = (s.strip() for s in item.split("="))
            p = indice(shift_ids, nom_p)
            if p in vus:
                raise ValueError(f"Maximum de poste dupliqué : {ligne}")
            vus.add(p)
            m_max_p[p] = entier(val)
        t_min, t_max, c_min, c_max, r_min, w_max = map(entier, (t_min,t_max,c_min,c_max,r_min,w_max))
        if t_min > t_max or c_min > c_max:
            raise ValueError(f"Bornes incohérentes : {ligne}")
        employes.append(objets.Employe([], t_min,t_max,c_min,c_max,r_min,w_max,m_max_p,{},{}))
    if not employes:
        raise ValueError("Aucun employé")

    for ligne in sections.get("DAYS_OFF", []):
        nom, *jours = [p.strip() for p in ligne.split(",")]
        employes[indice(staff_ids, nom)].R.extend(jour(j) for j in jours if j)

    for section, attr in (("SHIFT_ON_REQUESTS", "s"), ("SHIFT_OFF_REQUESTS", "no_s")):
        for ligne in sections.get(section, []):
            nom, j, poste, poids = champs(ligne, 4)
            requetes = getattr(employes[indice(staff_ids, nom)], attr)
            cle = (jour(j), indice(shift_ids, poste))
            # Deux lignes identiques sont ambiguës : refuser plutôt qu'écraser.
            if cle in requetes:
                raise ValueError(f"Requête dupliquée : {ligne}")
            requetes[cle] = entier(poids)

    couvertures = set()
    for ligne in sections["COVER"]:
        j, nom, besoin, manque, excedent = champs(ligne, 5)
        j, p = jour(j), indice(shift_ids, nom)
        if (j,p) in couvertures:
            raise ValueError(f"Couverture dupliquée : {ligne}")
        couvertures.add((j,p))
        postes[p].u_j[j], postes[p].v_min_j[j], postes[p].v_max_j[j] = map(entier,(besoin,manque,excedent))

    return objets.Modele(h, list(range(h)), list(range(h//7)), employes, postes), staff_names, shift_names


def sauvegarder_solution_ros(
    solution: objets.Solution,
    instance_file_path: str,
    output_name: str,
    id_to_staff: list[str],
    id_to_shift: list[str],
    h: int
) -> None:
    """
    Exporte une Solution au format XML .ros compatible avec Staff Roster Solutions.

    :param solution: Objet Solution contenant x_ejp[p][j][e] (booléen)
    :param instance_file_path: Nom ou chemin du fichier d'instance (ex: "Instance1.txt")
    :param output_name: Nom du fichier de sortie (ex: "Solution_Instance1.ros")
    :param id_to_staff: Liste des ID employés d'origine (ex: ['A', 'B', 'C', ...])
    :param id_to_shift: Liste des ID postes d'origine (ex: ['E', 'L'] ou ['D'])
    :param h: Horizon de planification (nombre de jours)
    """

    if not solution.dimensions_valides(len(id_to_shift), h, len(id_to_staff)) or not solution.valeurs_valides():
        raise ValueError("Affectations invalides pour l’export")
    if any(sum(solution.x_ejp[p][j][e] for p in range(len(id_to_shift))) > 1
           for j in range(h) for e in range(len(id_to_staff))):
        raise ValueError("Plusieurs postes pour un même employé et jour")

    roster = ET.Element("Roster", {
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "Roster.xsd"
    })

    # Nom du fichier d'instance de référence
    sched_file = ET.SubElement(roster, "SchedulingPeriodFile")
    # On garde de préférence uniquement le nom de base du fichier pour la portabilité
    
    instance_file_path = os.path.basename(instance_file_path).removesuffix(".txt") + ".ros"
    sched_file.text = instance_file_path

    nb_employes = len(id_to_staff)
    nb_postes = len(id_to_shift)

    # Pour chaque employé
    for e in range(nb_employes):
        emp_id_str = id_to_staff[e]
        employee_node = ET.SubElement(roster, "Employee", {"ID": emp_id_str})

        # Parcours chronologique des jours
        for j in range(h):
            # Recherche du poste affecté à l'employé e le jour j
            shift_affecte = None
            for p in range(nb_postes):
                # Dans Solution : x_ejp[p][j][e] vaut True si e est affecté au poste p le jour j
                if solution.x_ejp[p][j][e]:
                    shift_affecte = id_to_shift[p]
                    break  # Au plus un poste par jour
            
            # Si l'employé travaille ce jour-ci, on ajoute l'affectation
            if shift_affecte is not None:
                assign = ET.SubElement(employee_node, "Assign")
                day_elem = ET.SubElement(assign, "Day")
                day_elem.text = str(j)  # 0-indexed conforme au visualiseur
                shift_elem = ET.SubElement(assign, "Shift")
                shift_elem.text = str(shift_affecte)

    # Formatage XML indenté (Pretty Print)
    xml_str = ET.tostring(roster, encoding="utf-8")
    reparsed = minidom.parseString(xml_str)
    pretty_xml = reparsed.toprettyxml(indent="  ")

    with open(output_name, "w", encoding="utf-8") as f:
        f.write(pretty_xml)

    print(f"Solution sauvegardée avec succès dans : {output_name}")
      