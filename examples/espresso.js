// Baku Psychoscript. Copy espresso.js into a fresh folder and run in a fresh session.
// Generates an editable product shot entirely from profiles, materials and lights.
const root = fs.stat('espresso.js').path.slice(0, -'espresso.js'.length)
if (fs.exists('espresso.blend') || fs.exists('espresso.png')) throw Error('Use a new folder')
const sc = C.scene
const cube = D.objects.get('Cube'), light = D.objects.get('Light')
if (D.objects.length !== 3 || !sc.camera || !cube || !light) throw Error('Use a fresh factory session')
D.objects.remove(cube, {do_unlink:true})
D.objects.remove(light, {do_unlink:true})

function finish(name, color, roughness, metal = 0) {
  const m = D.materials.new(name)
  m.diffuse_color = [...color, 1]
  const input = m.node_tree.nodes.get('Principled BSDF').inputs
  input.get('Base Color').default_value = [...color, 1]
  input.get('Roughness').default_value = roughness
  input.get('Metallic').default_value = metal
  return m
}
const teal = finish('Peacock glaze', [.014,.146,.159], .19)
const coral = finish('Persimmon glaze', [.63,.105,.042], .22)
const brass = finish('Gilded edge', [.94,.54,.19], .20, .87)
const coffee = finish('Espresso', [.067,.014,.004], .16)
const crema = finish('Crema', [.43,.17,.042], .47)
const stone = finish('Travertine', [.49,.398,.32], .65)

function surface(name, points, faces, pos, mat) {
  const mesh = D.meshes.new(name)
  mesh.from_pydata(points, [], faces)
  mesh.update()
  mesh.shade_smooth()
  const obj = D.objects.new(name, mesh)
  sc.collection.objects.link(obj)
  obj.location = pos
  mesh.materials.append(mat)
  return obj
}

// Connect successive rings. Each profile runs from the underside to the inside.
function rings(name, pos, mat, rows, count, point) {
  const points = [], faces = []
  for (let i = 0; i < rows; ++i) {
    for (let j = 0; j < count; ++j) {
      points.push(point(i, j * 2 * Math.PI / count))
      if (i === 0) continue
      const a = (i-1)*count+j, b = (i-1)*count+(j+1)%count
      faces.push([a,b,b+count,a+count])
    }
  }
  return surface(name, points, faces, pos, mat)
}
function turn(name, pos, mat, profile) {
  return rings(name, pos, mat, profile.length, 128, (i,t) => {
    const [r,z] = profile[i]
    return [r*Math.cos(t), r*Math.sin(t), z]
  })
}
function set(name, x, y, side, glaze) {
  const p = [x,y,0]
  turn(name+' saucer', p, glaze, [
    [.001,.022],[.46,.022],[.5,0],[.61,0],[.65,.035],[.86,.062],[1.14,.137],
    [1.29,.20],[1.325,.226],[1.327,.25],[1.312,.27],[1.286,.269],
    [1.14,.216],[.91,.145],[.7,.112],[.6,.105],[.001,.105]])
  turn(name+' cup', p, glaze, [
    [.001,.13],[.35,.13],[.38,.105],[.45,.105],[.47,.126],[.47,.19],
    [.54,.23],[.605,.31],[.654,.42],[.69,.55],[.72,.72],[.742,.96],
    [.748,1.107],[.743,1.13],[.729,1.141],[.703,1.14],[.689,1.126],
    [.684,1.104],[.663,.73],[.61,.48],[.51,.32],[.36,.241],[.001,.24]])
  turn(name+' gilt', p, brass, [[.746,1.086],[.75,1.087],[.75,1.11],[.746,1.111]])
  turn(name+' coffee', p, coffee, [[.689,1.02],[.66,1.013],[.59,1.01],[.001,1.01]])
  turn(name+' crema', p, crema, [[.685,1.023],[.652,1.016],[.63,1.013],[.603,1.01]])
  rings(name+' handle', p, glaze, 65, 32, (i,t) => {
    const angle = (i/64-.5)*3.36
    const r = .077 + .028 * Math.pow(Math.sin(angle), 6)
    return [side*(.716+.048*Math.sin(angle)+(.362+r*Math.cos(t))*Math.cos(angle)),
            side*r*Math.sin(t), .691+(.30+r*Math.cos(t))*Math.sin(angle)]
  })
}
set('Dawn', -1.29,.77, -1, coral)
set('Dusk', 1.22,-.63, 1, teal)
surface('Table', [[-30,-30,0],[30,-30,0],[30,30,0],[-30,30,0]], [[0,1,2,3]], [0,0,0], stone)

function aim(obj, x,y,z) {
  obj.location = [x,y,z]
  obj.rotation_euler = [Math.atan2(Math.sqrt(x*x+y*y), z-.49),0,Math.atan2(x,-y)]
}
function softbox(name, pos, size, energy, color) {
  const lamp = D.objects.new(name, D.lights.new(name, 'AREA'))
  sc.collection.objects.link(lamp)
  lamp.data.energy = energy
  lamp.data.size = size
  lamp.data.color = color
  aim(lamp, ...pos)
}
softbox('Window', [-4,2.6,5.3], 2.15, 870, [1,.84,.68])
softbox('Fill', [3,-4,4], 4.5, 290, [.73,.87,1])
softbox('Ribbon', [3,3.5,3], 2, 280, [1,.93,.85])
aim(sc.camera, 0,-8.4,5.9)
sc.camera.data.lens = 55
sc.render.engine = 'CYCLES'
sc.render.resolution_x = 960
sc.render.resolution_y = 640
sc.render.resolution_percentage = 100
const still = await ba.render.frame({path:root+'espresso.png',engine:'CYCLES',device:'GPU',
  width:960,height:640,percentage:100,samples:32,attach:'none'})
if (still.stats?.is_blank || still.device_fallback_reason) throw Error('Check the GPU and render settings')
const project = await ba.session.save({path:root+'espresso.blend',compress:true})
return {scene:project.path, image:still.path, backend:still.device, ms:still.render_ms, stats:still.stats}
