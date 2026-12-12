
def hull_rock(name, parent, loc, scale, seed, mat, npts=22, rot=(0,0,0), fine=None):
    rs = random.Random(seed); bm = bmesh.new()
    for i in range(npts):
        while True:
            v = Vector((rs.uniform(-1,1), rs.uniform(-1,1), rs.uniform(-1,1)))
            if v.length <= 1: break
        v = v.normalized() * (0.78 + 0.22*rs.random())
        bm.verts.new((v.x*scale[0], v.y*scale[1], v.z*scale[2]))
    bmesh.ops.convex_hull(bm, input=bm.verts)
    o = mesh_from_bm(name, bm, parent, loc, rot)
    for p in o.data.polygons: p.use_smooth = False
    set_mat(o, mat)
    b = o.modifiers.new('bev','BEVEL'); b.width = 0.02*max(scale); b.segments = 2; b.limit_method='ANGLE'
    s = o.modifiers.new('sub','SUBSURF'); s.subdivision_type='SIMPLE'; s.levels=3; s.render_levels=3
    d = o.modifiers.new('d0','DISPLACE'); d.texture = fine or tex('rk_fine','CLOUDS',0.12); d.strength = 0.03*max(scale); d.mid_level=0.5
    t2 = tex('rk_chip','VORONOI',0.09); t2.distance_metric='DISTANCE'; d2 = o.modifiers.new('d1','DISPLACE'); d2.texture=t2; d2.strength=-0.025*max(scale); d2.mid_level=0.0
    return o
