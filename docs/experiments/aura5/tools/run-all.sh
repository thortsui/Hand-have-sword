# 整套測試（專案根目錄跑，輸出資料夾＝$1）；彼此獨立，一次三支
S="$1"
node tests/fx-world-test.js high > $S/t_world.log 2>&1 & node tests/dual-twohand-test.js > $S/t_dual.log 2>&1 & VS=neo node tests/fxq-game-test.js 150 40 > $S/d_s8.log 2>&1 & wait
node tests/storm-world-test.js high > $S/t_storm.log 2>&1 & node tests/boss-test.js high > $S/t_boss.log 2>&1 & node tests/orb5-setting-test.js > $S/t_set.log 2>&1 & wait
git checkout -- docs/experiments/fxq_bench/game_test.json docs/experiments/v0318_dual_twohand
for f in t_world t_dual t_storm t_boss t_set; do echo "== $f"; grep "✗" $S/$f.log | cut -c1-200; tail -1 $S/$f.log | cut -c1-200; done
tail -1 $S/d_s8.log | cut -c1-200; diff <(grep "招式：" $S/d_all.log) <(grep "招式：" $S/d_s8.log) >/dev/null && echo 逐招筆數與線上版相同 || echo 逐招筆數有差
