import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from tools.training_report import collect,refresh,ensure_running,NAME


def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')


class TrainingReport(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'prototype'
        self.run=self.root/'ai_lab/neural/example';self.run.mkdir(parents=True)
        self.status=dict(updates=180,current_hp=10,status='collecting',episodes=100,training_samples=1000,session_id=1,certified=False,validations=[])
        write(self.root/'ai_lab/neural/latest-run.json',dict(directory=str(self.run)))
        write(self.run/'status.json',self.status)
    def tearDown(self):self.temp.cleanup()
    def result(self,update=180,wins=3,formal=True):
        return dict(update=update,hp=10,seed_start=update,formal_budget=formal,baseline_adapter_version=3,
                    summary=dict(games=48,wins=wins,win_rate=wins/48,errors=0,unfinished=0))

    def test_new_results_update_same_outer_document_without_writing_training_data(self):
        source=self.run/'status.json';before=source.read_bytes();output=refresh(self.root)
        self.assertEqual(output,self.root.parent/NAME);first=output.read_text(encoding='utf-8')
        self.assertEqual(source.read_bytes(),before)
        result=self.result();write(self.run/'validation-0001.json',result)
        self.status['updates']=181;write(source,self.status);before=source.read_bytes()
        self.assertEqual(refresh(self.root),output);after=output.read_text(encoding='utf-8')
        self.assertNotEqual(first,after);self.assertIn('3/48',after);self.assertIn('<strong>181</strong>',after)
        self.assertEqual(source.read_bytes(),before)
        stamp=output.stat().st_mtime_ns;refresh(self.root);self.assertEqual(output.stat().st_mtime_ns,stamp)

    def test_partial_diagnostic_and_cancelled_results_never_become_formal_headline(self):
        write(self.run/'validation-0001.json',self.result())
        write(self.run/'validation-0002.json',self.result(181,48,False))
        cancelled=self.result(182,48);cancelled['games']=[dict(error='stop_requested')]
        write(self.run/'validation-0003.json',cancelled)
        write(self.run/'validation-0004-progress.json',dict(completed=2,scheduled=48))
        text=refresh(self.root).read_text(encoding='utf-8')
        headline=re.search(r'最近完整獨立勝率</span>\s*<strong>(.*?)</strong>',text).group(1)
        self.assertEqual(headline,'6.2%');self.assertIn('診斷，不計晉級',text);self.assertIn('中止，不計晉級',text)
        self.assertEqual(len(collect(self.root)['validations']),3)

    def test_current_session_does_not_use_previous_session_batch_progress(self):
        write(self.run/'update-000181-progress.json',dict(completed=64,scheduled=64))
        write(self.run/'settings-session-1.json',{})
        import os
        session=self.run/'settings-session-1.json';old=self.run/'update-000181-progress.json'
        os.utime(old,(1,1));os.utime(session,(2,2))
        self.assertIsNone(collect(self.root)['progress'])
        write(old,dict(completed=4,scheduled=64));self.assertEqual(collect(self.root)['progress']['completed'],4)

    def test_corrupt_source_keeps_last_readable_document_and_escapes_error_text(self):
        self.status['error']='<script>alert(1)</script>';write(self.run/'status.json',self.status)
        path=refresh(self.root);before=path.read_bytes();self.assertNotIn(b'<script>',before)
        (self.run/'status.json').write_text('{broken',encoding='utf-8')
        with self.assertRaises(ValueError):refresh(self.root)
        self.assertEqual(path.read_bytes(),before)

    def test_existing_watcher_is_not_launched_again(self):
        with patch('tools.training_report.busy',return_value=True),patch('tools.training_report.subprocess.Popen') as spawn:
            self.assertIsNone(ensure_running(self.root));spawn.assert_not_called()

    def test_major_rounds_show_each_result_and_the_next_suggestion(self):
        home=self.root/'ai_lab/rounds/card';row=lambda wins:dict(update=40,hp=10,seed_start=1,wins=wins,games=96,win_rate=wins/96,wilson95=[0,1],errors=0,unfinished=0)
        write(home/'state.json',dict(round=2,status='between_rounds',updates_per_round=20,eval_seeds=48,champion=str(self.run),recipe=dict(opponent_weights={})))
        write(home/'rounds/0000/report.json',dict(round=0,kind='bootstrap',decision='bootstrap',champion_validation=row(20),
                                                  reference=dict(summary=row(18),paired=dict(z=.5)),next=[]))
        write(home/'rounds/0001/report.json',dict(round=1,kind='contest',decision='adopted',change=dict(key='lr_down',label='學習率減半',detail='學習率 0.0003 → 0.00015'),
                                                  control=row(22),challenger=row(30),champion_validation=row(30),problems=[],
                                                  paired=dict(games=96,control_wins=22,challenger_wins=30,better=14,worse=6,z=1.79,threshold=1.),
                                                  next=[dict(key='episodes_up',label='每次更新的對局數加倍',change='每次更新局數 64 → 128',reasons=['學習方向更準'])]))
        write(self.root/'ai_lab/reporting/focus.json',dict(mode='rounds',controller='ai_lab/rounds/card'))
        text=refresh(self.root).read_text(encoding='utf-8')
        self.assertIn('z = +1.79',text);self.assertIn('採用，之後改用新設定',text);self.assertIn('每次更新的對局數加倍',text)
        self.assertIn('30/96',text);self.assertIn('舊模型：18/96',text)

    def test_holdout_results_appear_separately_from_development_validation(self):
        write(self.run/'validation-0001.json',self.result())
        held=self.result(190,40);held['summary'].update(games=80,wins=64,win_rate=.8)
        write(self.run/'holdout-0001.json',held)
        text=refresh(self.root).read_text(encoding='utf-8')
        self.assertIn('最終封存驗收：</b>64/80',text);self.assertIn('目標尚未達成',text)

    def test_ygo_evaluation_protocols_are_not_combined(self):
        from tools.training_report import collect_ygo
        focus=dict(run=str(self.run),rules_epoch=dict(version='v1.12.2'),
                   evaluation_epoch=dict(protocol='cpp-wall4-cuda-v1'))
        base=dict(rules='v1.12.2',summary=dict(games=96,wins=70,win_rate=70/96))
        write(self.run/'validations/validation-0001.json',dict(base,number=1,update=10))
        write(self.run/'validations/validation-0002.json',dict(base,number=2,update=20,evaluation_protocol='cpp-wall4-cuda-v1'))
        write(self.run/'validations/ruler-u000010.json',dict(base,update=10))
        write(self.run/'validations/ruler-u000020.json',dict(base,update=20,evaluation_protocol='cpp-wall4-cuda-v1'))
        data=collect_ygo(self.root,focus)
        self.assertEqual([r['number'] for r in data['validations']],[2])
        self.assertEqual([r['update'] for r in data['rulers']],[20])
        self.assertTrue((self.run/'validations/validation-0001.json').exists())

    def test_cuda_worker_progress_alone_does_not_rewrite_large_report(self):
        from tools.training_report import stable_ygo
        before=dict(status=dict(updates=1,pending_validation=dict(done=1,total=96)),
                    evaluation_active=dict(status='running',done=1,seconds=10))
        after=dict(status=dict(updates=1,pending_validation=dict(done=2,total=96)),
                   evaluation_active=dict(status='running',done=2,seconds=20))
        self.assertEqual(stable_ygo(before),stable_ygo(after))
        after['status']['updates']=2
        self.assertNotEqual(stable_ygo(before),stable_ygo(after))

    def test_effective_tip_weight_is_not_the_faded_initial_recipe(self):
        from tools.training_report import current_tip_settings
        status=dict(recipe=dict(advice=.05,advice_fade=2000,encourage=.02,encourage_fade=0,guided_tries=None))
        row=dict(guided=dict(cpp=dict(advised_rows=40)),metrics=dict(advice_loss=0.,encourage_weight=.02))
        tips=current_tip_settings(status,[row])
        self.assertEqual(tips['advice'],0.)
        self.assertIn('不強制嘗試',tips['text']);self.assertIn('鼓勵權重 0.02，不遞減',tips['text'])
        row['metrics'].update(advice_weight=.01,advice_loss=.3)
        self.assertEqual(current_tip_settings(status,[row])['advice'],.01)
        self.assertIsNone(current_tip_settings(status,[])['advice'])

    def test_ygo_counts_and_current_training_description_reconcile(self):
        status=dict(self.status,updates=8710,current_hp=8,status='training',
            games=dict(selfplay=2,versus=3,baseline=4,cpp_hell=5,human_midgame=6),
            recipe=dict(advice=.05,advice_fade=2000,encourage=.02,encourage_fade=0,shaping=.05))
        write(self.run/'status.json',status)
        write(self.root/'ai_lab/reporting/focus.json',dict(mode='ygo',run=str(self.run),notices=['本次接入','歷史上曾經暫停']))
        row=dict(update=8710,current_hp=8,time='2026-11-12 01:00:00',games=10,rows=100,batch_seconds=1.,
            metrics=dict(advice_loss=0.,encourage_weight=.02),guided=dict(cpp=dict(advised_rows=40,chose_avoided=3)))
        (self.run/'metrics.jsonl').write_text(json.dumps(row)+'\n',encoding='utf-8')
        text=refresh(self.root).read_text(encoding='utf-8')
        # 2026-11-30 report reorganization: the per-opponent cumulative line and the 舊地獄 cumulative column were removed
        # (the opponent table shows the recent mix); the total still reconciles 2+3+4+5+6 = 20 games.
        self.assertIn('累計 8,710 次更新、20 局',text)
        self.assertIn('本批未執行糾正項（有效權重 0）',text)
        self.assertNotIn('有 — 的機率強制模型去做',text)
        self.assertIn('不建議的下法',text);self.assertIn('不是規則違規率',text)
        self.assertNotIn('的累計戰績',text)  # removed 2026-11-12 (user); the recent-updates table keeps its running columns
        self.assertNotIn('舊地獄局（累計）',text)
        self.assertIn('<th>地獄局</th>',text);self.assertIn('<th>雙模型局</th>',text)
        self.assertIn('勝率只算敵人 10 血的局',text)
        self.assertIn('<summary>歷史事件紀錄',text)
        self.assertNotIn('輸局檢討',text)

    def test_ygo_loss_attribution_summary_is_shown_without_private_positions(self):
        from tools.training_report import token_text
        write(self.run/'status.json',dict(self.status,updates=9440,current_hp=8,status='training',games={},recipe={}))
        write(self.root/'ai_lab/reporting/focus.json',dict(mode='ygo',run=str(self.run)))
        (self.run/'metrics.jsonl').write_text(json.dumps(dict(update=9440,current_hp=8,time='2026-11-12 01:00:00',games=10,rows=100,batch_seconds=1.,metrics={}))+'\n',encoding='utf-8')
        play=lambda base:dict(type='play',base=base,plans=[dict(type='play',base=base)])
        row=dict(game='5000396003-1',n=20,round=3,hp=[8,10],value=.3,drop=.45,actual=play('H3'),actual_probability=.6,actual_win_rate=.75,actual_games=4,
                 best=play('CA'),best_probability=.3,best_win_rate=1.,best_games=4,gain=.25,options=5,error_count=0,sample_errors=[])
        broken=dict(row,game='5000396021-0',n=60,gain=None,actual_win_rate=None,best_win_rate=None,error_count=96,sample_errors=["ValueError('Sampled position offers different options')"])
        summary=dict(meta=dict(protocol='loss-attribution-v1',update=9440,hp=8,budget=.5,seed_start=5000396001,seeds=24,worlds=4,top=3,max_options=8),
                     games=48,lost=16,reports=16,rows=[row,broken],turning_points=[dict(game='5000396003-1',n=20,gain=.25)],finished='2026-11-12 13:00:00')
        write(self.run/'diagnostics/loss-attribution/ema-009440-hp8/summary.json',summary)
        write(self.run/'diagnostics/loss-attribution/ema-009440-hp8/attribution/5000396003-1.json',dict(candidates=[dict(options=[dict(position='secret')])]))
        text=refresh(self.root).read_text(encoding='utf-8')
        # 2026-11-13 (user): one-off work stays out of the report; the section renders only when CONTINUOUS_ONLY is off.
        self.assertNotIn('輸局檢討',text);self.assertNotIn('secret',text)
        import tools.training_report as module
        with patch.object(module,'CONTINUOUS_ONLY',False):text=module.render_ygo(module.collect_ygo(self.root,dict(mode='ygo',run=str(self.run))))
        self.assertIn('輸局檢討',text);self.assertIn('發動 紅心3（慾望之泉）',text);self.assertIn('發動 梅花A（天降祥瑞）',text)
        self.assertIn('第 2 局（後手）第 3 回合，雙方血量 8 對 10：模型選了「發動 紅心3（慾望之泉）」（當時它有 60% 的把握），接著打完贏了 75%（4 次裡贏 3 次）。'
                      '如果改成「發動 梅花A（天降祥瑞）」，贏 100%（4 次裡贏 4 次），多 25%。模型當時只給這個選項 30% 的機率。',text)
        self.assertIn('+25%',text);self.assertIn('無法檢查',text);self.assertNotIn('secret',text)
        self.assertIn('summary.md',text);self.assertIn('<strong>1 步</strong>',text);self.assertIn('<strong>輸 16 局</strong>',text)
        self.assertEqual(token_text(dict(type='play',base='S2',plans=[dict(type='play',base='S2'),dict(type='play',base='S2',target_base='D2',target_own=True)])),
                         '發動 黑桃2（祕術復甦）；接著可能：發動 黑桃2（祕術復甦），對象：己方 方塊2（儀式降臨）')


    def test_ygo_signal_pilot_is_reported_in_plain_language(self):
        write(self.run/'status.json',dict(self.status,updates=9750,current_hp=8,status='training',games={},recipe={}))
        write(self.root/'ai_lab/reporting/focus.json',dict(mode='ygo',run=str(self.run)))
        (self.run/'metrics.jsonl').write_text(json.dumps(dict(update=9750,current_hp=8,time='2026-11-12 01:00:00',games=10,rows=100,batch_seconds=1.,metrics={}))+'\n',encoding='utf-8')
        folder=self.run/'diagnostics/critic-ab/ab01'
        write(folder/'study.json',dict(games=1792,heldout_games=512,baseline=dict(deployed_frozen_ev_heldout=.17,own_head_ev_heldout=.1),ceiling=[dict(heldout_ev=.19)]))
        write(folder/'plan.json',dict(protocol='critic-ab-v1',note='為什麼做這個試驗',source_update=9750,hp=8,updates=200,eval_every=50,eval_seeds=400,exam_seeds=200,
            games_per_update=256,hell_games_per_update=64,study=str(folder/'study.json'),
            arms=dict(A=dict(overrides={}),B=dict(overrides=dict(label='回報多看近期（lambda 0.95）',gae_lambda=.95)))))
        cell=lambda wins,**extra:dict(wins=wins,games=800,wilson95=[0,1],**extra)
        write(folder/'status.json',dict(status='waiting',waiting_for='weekday_evening_cpu_limit',completed=dict(A=50,B=50),
            comparison=[dict(tag='0000',arms=dict(A=cell(560),B=cell(560,a_only=0,b_only=0,difference=0.,p_value=1.))),
                        dict(tag='0050',arms=dict(A=cell(560),B=cell(620,a_only=40,b_only=100,difference=.075,p_value=.0001))),
                        dict(tag='exam0200',arms=dict(A=cell(500)))],
            training=dict(A=[dict(first=1,last=50,updates=50,hell_games=2400,hell_wins=1680,extra_games=800,extra_wins=480)],
                          B=[dict(first=1,last=30,updates=30,hell_games=1500,hell_wins=1125,extra_games=500,extra_wins=320)])))
        self.assertNotIn('對照試驗：改進學習訊號有沒有用',refresh(self.root).read_text(encoding='utf-8'))  # one-off pilots stay out (2026-11-13, user)
        import tools.training_report as module
        render=lambda:module.render_ygo(module.collect_ygo(self.root,dict(mode='ygo',run=str(self.run))))
        with patch.object(module,'CONTINUOUS_ONLY',False):
            self.assertNotIn('結論：',render())
            (folder/'conclusion.txt').write_text('沒有證實有效 <b>',encoding='utf-8')
            text=render();self.assertIn('<b>結論：</b>沒有證實有效 &lt;b&gt;',text)
        self.assertIn('對照試驗：改進學習訊號有沒有用',text);self.assertIn('為什麼做這個試驗',text);self.assertIn('回報多看近期（lambda 0.95）',text)
        self.assertIn('現行設定',text);self.assertIn('50 / 200 次更新',text);self.assertIn('平日晚上 18:00～02:00 依 CPU 限制不跑',text)
        self.assertIn('0（起點，兩組相同）',text);self.assertIn('還看不出差別',text);self.assertIn('B 組明顯較強',text);self.assertIn('+7.5%',text)
        self.assertIn('200（對手改成每步想 4 秒）',text);self.assertIn('另一組尚未評估',text)
        self.assertIn('70.0%（2400 局）',text);self.assertIn('75.0%（1500 局）（進行中）',text);self.assertIn('能解釋 17% 的勝負',text);self.assertIn('重新練到最好是 19%，沒有明顯比現在好',text)


if __name__=='__main__':unittest.main()
