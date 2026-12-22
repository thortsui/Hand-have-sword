# 接進遊戲後的整套測試（在專案根目錄跑）：輸出資料夾＝$1
S="$1"
node tests/storm-world-test.js high > $S/t_storm.log 2>&1 &
VS=neo node tests/fxq-game-test.js 150 40 > $S/d_s7.log 2>&1 & wait
node tests/fx-world-test.js high > $S/t_world.log 2>&1 &
node tests/dual-twohand-test.js > $S/t_dual.log 2>&1 & wait
node tests/orb5-setting-test.js > $S/t_set.log 2>&1 &
node tests/boss-test.js high > $S/t_boss.log 2>&1 & wait
WARM=1 node docs/experiments/storm5/tools/first-cast.js "$(pwd -W)" x neo > $S/t_warm.log 2>&1
node docs/experiments/storm5/tools/around.js "$(pwd -W)" $S/ar.jpg neo > $S/ar.log 2>&1
node docs/experiments/storm5/tools/game.js "$(pwd -W)" docs/experiments/storm5/ingame.jpg neo > $S/g.log 2>&1
git checkout -- docs/experiments/fxq_bench/game_test.json docs/experiments/v0318_dual_twohand
for f in t_storm t_world t_dual t_set t_boss; do echo "== $f"; grep "✗" $S/$f.log | cut -c1-300; tail -1 $S/$f.log | cut -c1-200; done
grep -E "✗|不一樣|Error" $S/d_s7.log | cut -c1-200; diff <(grep "招式：" $S/d_all.log) <(grep "招式：" $S/d_s7.log) > $S/dd.txt && echo 逐招筆數與線上版相同 || { echo 逐招筆數有差：; head -20 $S/dd.txt | cut -c1-250; }
cut -c1-120 $S/t_warm.log; tail -1 $S/ar.log | cut -c1-200; tail -1 $S/g.log | cut -c1-200
