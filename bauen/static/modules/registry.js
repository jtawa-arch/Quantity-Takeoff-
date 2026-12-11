// Explicit action registry: shared functions are resolved after initialization.
export const actions=Object.create(null);
export function register(entries){for(const [name,fn] of Object.entries(entries)){if(actions[name])throw Error('Duplicate action: '+name);actions[name]=fn;}}
export function useActions(names){return Object.fromEntries(names.map(name=>[name,(...args)=>{if(!actions[name])throw Error('Uninitialized action: '+name);return actions[name](...args);} ]));}
