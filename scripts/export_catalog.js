const fs=require('fs');const s=fs.readFileSync(process.argv[2],'utf8');
const body=s.slice(s.indexOf('const R='),s.indexOf('// Store memberships'));
const f=new Function(body+';return {R,CAT,TAX,EA,A,P};');const d=f();
const out=process.argv[3];
fs.writeFileSync(out+'/retailers.json',JSON.stringify(d.R.map(n=>({name:n})),null,1));
fs.writeFileSync(out+'/categories.json',JSON.stringify(Object.entries(d.TAX).map(([k,subs])=>({key:k,name:d.CAT[k],subcategories:subs})),null,1));
fs.writeFileSync(out+'/articles.json',JSON.stringify(Object.entries(d.A).map(([k,[kind,title,file]])=>({key:k,kind,title,url:d.EA+file,source:'REI Expert Advice'})),null,1));
fs.writeFileSync(out+'/products.json',JSON.stringify(d.P.map(p=>({brand:p.b,name:p.n,sport:p.c,subcategory:p.s,leaf:p.l,list_price:p.m,sizes:p.sz,footwear:!!p.fw,newer_model_out:!!p.roll,icon:p.i,articles:p.a.map(k=>({key:k.replace('!',''),features_product:k[0]==='!'}))})),null,1));
console.log(d.P.length,'products',Object.keys(d.A).length,'articles');
