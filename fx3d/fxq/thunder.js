// fx3d/fxq/thunder.js — 快速版特效（動漫平塗）的「雷」模組：只是把 core.js 裡的同名函式轉出來，讓遊戲照原本的模組名稱載入（介面跟精美版 fx3d/classic/thunder.js 一樣）
import * as Q from './core.js';
const EL = 2;   // 精美版每個元素一個模組（不看 opts.el）→ 這裡固定成這個元素
export const setViewportHeight = Q.setViewportHeight;
export const createOrb = (o = {}) => Q.createOrb({ ...o, el: EL });
export const createBolt = (o = {}) => Q.createBolt({ ...o, el: EL });
export const createExplosion = (o = {}) => Q.createExplosion({ ...o, el: EL });
export const createNova = (o = {}) => Q.createNova({ ...o, el: EL });
export const createPillar = (o = {}) => Q.createPillar({ ...o, el: EL });
export const createVortex = (o = {}) => Q.createVortex({ ...o, el: EL });
export const createMeteor = (o = {}) => Q.createMeteor({ ...o, el: EL });
