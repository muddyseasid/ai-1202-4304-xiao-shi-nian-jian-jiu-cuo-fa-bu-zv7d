from functools import lru_cache
from .contracts import Hit, Retrieval, visible_listing
from .postings import Postings, domain_lane, rank_fuse
from ..primitives import Problem, decode, stable
from ..scope import in_scope, scope_of, scope_signature


@lru_cache(maxsize=12)
def scoped_index(serialized, signature):
    return Postings(decode(serialized))


def retrieve(intent, edition, frame, live):
    labels = (edition.number, edition.stamp)
    scope = scope_of(intent.facts)
    if labels != (intent.edition,intent.stamp) or live.edition != labels[0]:
        raise Problem('RETRIEVAL_VERSION_CHANGED',status=409)
    if intent.scope_stamp != scope_signature(edition.rows,scope):
        raise Problem('RETRIEVAL_VERSION_CHANGED',status=409)
    eligible_rows = tuple(row for reference,row in sorted(edition.rows.items())
                          if in_scope(row,scope)
                          and visible_listing(row,frame.actor,frame.at,live.states.get(reference)))
    route_labels = ('lexical','facet','domain')
    if not eligible_rows or not intent.positive:
        return Retrieval(*labels,(),len(eligible_rows),dict.fromkeys(route_labels,0))
    indexed = scoped_index(stable(eligible_rows),intent.scope_stamp)
    terms = intent.positive
    visible = indexed.eligible(intent.excluded)
    broad = indexed.lexical(terms,visible)
    exact = indexed.secondary(terms,visible)
    palette = domain_lane(indexed,intent,set(broad).union(exact))
    counts = {name:len(values) for name,values in zip(route_labels,(broad,exact,palette),strict=True)}
    scores = rank_fuse(dict(zip(route_labels,(broad,exact,palette),strict=True)),max(16,frame.size*4))
    ledger = []
    for ref in sorted(scores,key=lambda ref:(-scores[ref][0],ref)):
        rating,evidence = scores[ref]
        entity = indexed.documents[ref]
        ledger.append(Hit(entity,rating,evidence,indexed.matched(ref,terms),labels[0]))
    return Retrieval(*labels,tuple(ledger),len(eligible_rows),counts)
