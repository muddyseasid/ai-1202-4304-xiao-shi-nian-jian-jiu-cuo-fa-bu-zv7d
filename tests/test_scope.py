from dataclasses import replace

from yearleaf.amendment_register.contracts import LiveView
from yearleaf.gazette_releases.contracts import Edition
from yearleaf.page_concordance.service import retrieve
from yearleaf.primitives import Problem, RequestFrame
from yearleaf.scope import scope_signature
from yearleaf.yearbook_lookup.service import prepare
from tests import Workspace


def listing(key, volume, part, page, relation, replaces, label, body, tags, group,
            revision=1, printed_at=50):
    return {'key':key,'revision':revision,'label':label,'body':body,'market':'library',
            'group':group,'opens':0,'closes':4102444800,'audience':['reader','reviewer'],
            'tags':list(tags),'fields':{'volume':volume,'part':part,'page':page,
            'relation':relation,'replaces':replaces,'printed_at':printed_at}}


def target_volume_rows():
    return [
        listing('n1',1988,'north',146,'original','root','北院年鉴初印装订页','北院年鉴初印装订页',('北院','年鉴'),'north',printed_at=10),
        listing('n2',1988,'north',164,'correction','n1','北院年鉴勘误页','北院年鉴勘误复核页',('北院','年鉴','复核'),'north',printed_at=20),
    ]


def unrelated_rows(count=40):
    return [listing(f'sx{i}',1989,'south',500+i,'original','root','北院年鉴 复核 沿革','北院年鉴 复核 沿革 北院年鉴 复核 沿革',('北院','年鉴','复核','沿革'),f'h{i}',printed_at=5) for i in range(count)]


class TestScope(Workspace):
    question = {'request':'scope-1','query':'查 北院年鉴 复核 沿革','at':200,
                'facts':{'volume':1988,'part':'north','original_ok':True},'limit':6}

    def live(self, edition=1):
        return LiveView(edition,0,{})

    def catalog(self, extra=()):
        rows = target_volume_rows() + list(extra)
        staged = self.desk.stage({'batch':'scope-base','rows':rows})
        return self.desk.release({'expected':0,'batch':staged['batch'],'aliases':[],'at':100})

    def observable(self, receipt):
        # 别卷增删只影响版本号与请求号，不应改变本卷结果。
        return {key:value for key,value in receipt.items()
                if key not in ('request','edition','settings_stamp','versions')}

    def test_other_volume_edits_leave_target_rank_and_receipt_untouched(self):
        self.catalog()
        baseline = self.desk.lookup(self.question,self.reader)
        staged = self.desk.stage({'batch':'other-volume','rows':unrelated_rows()})
        self.desk.release({'expected':1,'batch':staged['batch'],'at':300})
        grown = self.desk.lookup({**self.question,'request':'scope-2'},self.reader)
        self.assertEqual(self.observable(baseline),self.observable(grown))

        removed = [{'key':f'sx{i}','revision':2,'withdraw':True} for i in range(40)]
        staged = self.desk.stage({'batch':'other-volume-drop','rows':removed})
        self.desk.release({'expected':2,'batch':staged['batch'],'at':400})
        shrunk = self.desk.lookup({**self.question,'request':'scope-3'},self.reader)
        self.assertEqual(self.observable(baseline),self.observable(shrunk))

    def test_receipt_counts_stay_within_the_requested_volume(self):
        self.catalog()
        baseline = self.desk.lookup(self.question,self.reader)
        staged = self.desk.stage({'batch':'other-volume','rows':unrelated_rows()})
        self.desk.release({'expected':1,'batch':staged['batch'],'at':300})
        grown = self.desk.lookup({**self.question,'request':'scope-2'},self.reader)
        self.assertEqual(grown['metrics'],baseline['metrics'])
        self.assertEqual(grown['retrieval_paths'],baseline['retrieval_paths'])
        self.assertEqual(grown['rows'][0]['rank'],1)

    def test_index_is_invalidated_only_by_its_own_volume(self):
        rows = {row['key']:row for row in target_volume_rows()}
        frame = RequestFrame.read(self.question,self.reader)
        original = Edition(number=1,stamp='one',rows=rows,aliases=())
        terms = prepare(frame,original)
        self.assertEqual(terms.scope_stamp,scope_signature(rows,(1988,'north')))

        south = {row['key']:row for row in unrelated_rows()}
        wider = Edition(number=2,stamp='two',rows=rows|south,aliases=())
        self.assertEqual(prepare(frame,wider).scope_stamp,terms.scope_stamp)

        changed = {**rows,'n2':{**rows['n2'],'label':'北院年鉴勘误页 复核修订'}}
        sliced = Edition(number=3,stamp='three',rows=changed,aliases=())
        self.assertNotEqual(prepare(frame,sliced).scope_stamp,terms.scope_stamp)

    def test_retrieval_rejects_a_slice_changed_after_preparation(self):
        rows = {row['key']:row for row in target_volume_rows()}
        frame = RequestFrame.read(self.question,self.reader)
        catalog = Edition(number=1,stamp='one',rows=rows,aliases=())
        terms = prepare(frame,catalog)
        mutated = replace(catalog,rows={**rows,'n2':{**rows['n2'],'page':165}})
        with self.assertRaisesRegex(Problem,'RETRIEVAL_VERSION_CHANGED'):
            retrieve(terms,mutated,frame,self.live(catalog.number))

    def test_short_name_and_single_character_reach_the_facet_path(self):
        rows = target_volume_rows()
        staged = self.desk.stage({'batch':'short','rows':rows})
        self.desk.release({'expected':0,'batch':staged['batch'],
                           'aliases':[{'term':'北院纪','target':'北院 年鉴'}],'at':100})
        for index,query in enumerate(('北院纪','北院','北')):
            answer = self.desk.lookup({**self.question,'request':f'short-{index}','query':'查 '+query},self.reader)
            self.assertEqual(answer['status'],'matched')
            self.assertIn('n2',{row['key'] for row in answer['rows']})
            self.assertEqual(answer['rows'][0]['reason'],'LATEST_CORRECTION')
