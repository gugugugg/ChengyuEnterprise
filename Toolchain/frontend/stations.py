from journey import *
with visit('/') as p:
 p.set_default_timeout(30000)
 failures=[]
 p.on('response', lambda r: failures.append((r.url,r.status)) if r.status>=400 else None)
 p.on('pageerror',lambda e:failures.append(str(e)))
 title=p.locator('.workspace-view h1').first
 for role in ['门店收银','仓库作业','集团总部']:
  if not p.url.endswith('/'): p.goto(BASE+'/')
  p.locator('label.role').filter(has_text=role).click()
  control(p,'进入'+role).click()
  menu=p.locator('.workbench>aside nav a')
  menu.first.wait_for()
  title.wait_for()
  links=menu.evaluate_all("items=>items.map(a=>[a.getAttribute('aria-label'),a.href])")
  print(role,len(links))
  for name,path in links:
   if p.url!=path:
    previous=title.element_handle()
    p.locator('.workbench>aside nav').get_by_role('link',name=name,exact=True).click()
    p.wait_for_url(path)
    previous.wait_for_element_state('hidden')
   title.wait_for()
   p.locator('.workspace-view [role=status].empty-state').first.wait_for(state='hidden')
   alerts=p.locator('.workspace-view [role=alert]').all_inner_texts()
   print('  ',path.split('#')[-1],name,'|',title.inner_text(),alerts)
   lines=[]
   for width,height in [(1440,960),(390,844)]:
    p.set_viewport_size({'width':width,'height':height})
    result=p.evaluate("""() => ({
     title:document.querySelector('.workspace-view h1')?.innerText,
     overflow:document.documentElement.scrollWidth-innerWidth,
     errors:document.querySelector('.workspace-view [role=alert]')?.innerText
    })""")
    if result['overflow']>1 or result.get('errors'):
     lines.append(result)
     shot(p,'route-'+path.split('#')[-1].strip('/').replace('/','-')+'-'+str(width))
   if lines:print('trouble',path,lines)
   p.set_viewport_size({'width':1440,'height':960})
 print('service errors',failures)
