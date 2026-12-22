# Blender 內執行：匯出用材質（只留 glTF 看得懂的節點）、把手的倍率與髮色烤進貼圖。go(暫存資料夾)；要先跑過 head_skin／hair_cards2
import bpy,numpy as np
pr=lambda m:next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
def simple(name,**k):
    m=bpy.data.materials.get(name)
    if m:bpy.data.materials.remove(m)
    m=bpy.data.materials.new(name);m.use_nodes=True;b=pr(m)
    for a,v in k.items():b.inputs[a.replace('_',' ')].default_value=v
    return m,b
def img(m,path,sock,cs='sRGB',alpha=None):
    n=m.node_tree.nodes.new('ShaderNodeTexImage');n.image=bpy.data.images.load(path,check_existing=True);n.image.reload();n.image.colorspace_settings.name=cs
    if sock:m.node_tree.links.new(n.outputs['Color'],pr(m).inputs[sock])
    return n
def go(T):
    sc=bpy.data.scenes['HERO'];L=lambda m,a,b:m.node_tree.links.new(a,b)
    m,b=simple('M_skin2_face',Roughness=.5);img(m,T+'/gx_face.jpg','Base Color');h=sc.objects['H_head']
    for i in range(len(h.data.materials)):h.data.materials[i]=m
    m,b=simple('M_skin2_hand',Roughness=.5);img(m,T+'/gx_hand.jpg','Base Color');h=sc.objects['H_hands']
    for i in range(len(h.data.materials)):h.data.materials[i]=m
    m,b=simple('M_hair2',Roughness=.55);n=img(m,T+'/gx_hair.png','Base Color');g=m.node_tree.nodes.new('ShaderNodeMath');g.operation='GREATER_THAN';g.inputs[1].default_value=.5;L(m,n.outputs['Alpha'],g.inputs[0]);L(m,g.outputs[0],b.inputs['Alpha']);b.inputs['Specular IOR Level'].default_value=.3
    for o in sc.objects:
        if o.name.startswith('Hh_'):o.data.materials.clear();o.data.materials.append(m)
    N=bpy.data.materials['N_cloth']
    for k in list(N.node_tree.links):
        if k.to_node.type=='BSDF_PRINCIPLED' and k.to_socket.name=='Normal':N.node_tree.links.remove(k)
    nm=next(n for n in N.node_tree.nodes if n.type=='NORMAL_MAP');L(N,nm.outputs[0],pr(N).inputs['Normal'])
