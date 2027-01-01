const fs = require('fs')
const assert = require('assert').strict
const read = path => fs.readFileSync(__dirname + '/' + path, 'utf8')
const source = read('index.html').split('<script>')[1].split('</script>')[0]
const element = {}
const parse = new Function('document', source.split('const nativeRoom=')[0] + '\nreturn parse')({getElementById: () => element})
const log = read('agent.example.jsonl')
const schema = JSON.parse(read('agent-report.schema.json'))
const reports = log.trim().split('\n').map(line => JSON.parse(line))
for (const report of reports) {
  for (const field of schema.required) assert.ok(report[field])
  assert.ok(schema.properties.state.enum.includes(report.state))
}
const current = parse(log)
assert.equal(current.size, 1)
const agent = current.get('api-01')
assert.equal(agent.name, 'search')
assert.equal(agent.taskId, 'T-43')
assert.equal(agent.history[1].taskId, 'T-42')
assert.equal(agent.history.length, 4)
const next = {...reports[0]}
delete next.pod
assert.equal(parse(log + JSON.stringify(next)).get(next.id).pod, undefined)
delete next.name
assert.throws(() => parse(JSON.stringify(next)))
assert.equal(parse(read('example.jsonl')).get('api-01').task, '検索API')

const nodes = {}
const createElement = () => ({
  children: [],
  append(...items){this.children.push(...items)},
  replaceChildren(){this.children=[]}
})
const posted = []
const render = new Function('document', 'window', source.split('window.onresize=draw')[0] + '\nreturn showQuestions')(
  {getElementById: id=>nodes[id]??=createElement(), createElement},
  {webkit:{messageHandlers:{room:{postMessage:msg=>posted.push(msg)}}}})
render({questions:[{id:'Q1',name:'test',question:'色は？',options:['赤','青']}]})
const buttons = nodes.questions.children[0].children[2].children
buttons[1].onclick()
assert.deepEqual(posted,[{action:'answer',id:'Q1',option:'青'}])
assert.ok(buttons.every(b=>b.disabled))
render({questions:[]})
assert.equal(nodes.questions.children.length,0)

const elements = {}
function makeNode(){
  return {...createElement(),style:{},dataset:{},querySelectorAll:()=>[],
    lastChild:{...createElement(),style:{}}, getBoundingClientRect:()=>({})}
}
const app = new Function('document','window','innerWidth','matchMedia',source.split('window.onresize=draw')[0]+
 '\nreturn {showAgents,receiveRoom}')({getElementById:id=>elements[id]??=makeNode(),createElement:makeNode},{},1100,()=>({matches:true}))
for(const [state,index] of [['idle',1],['working',0],['waiting',2],['working',0],['blocked',3],['done',1]]){
  app.showAgents([{...reports[0],state}])
  assert.equal(elements.floor.children.length,4)
  assert.equal(elements.floor.children[index].lastChild.children.length,1)
}
app.showAgents([])
assert.equal(elements.total.textContent,'0人')
app.receiveRoom({log,targets:[],title:'test'})
app.showAgents([])
assert.equal(elements.total.textContent,'1人')

const live = new Function('document','window','innerWidth','matchMedia',source.split('window.onresize=draw')[0]+
 '\nreturn showQuestions')({getElementById:id=>elements[id]??=makeNode(),createElement:makeNode},
 {webkit:{messageHandlers:{room:{postMessage:msg=>posted.push(msg)}}}},1100,()=>({matches:true}))
live({agents:[{...reports[0],state:'working'}],liveTargets:['api-01'],questions:[]})
elements.floor.children[0].lastChild.children[0].onclick({})
assert.deepEqual(posted.at(-1),{action:'focus',id:'api-01'})
