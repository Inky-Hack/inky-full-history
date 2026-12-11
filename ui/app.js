// STUB: polls /state every 500 ms.
setInterval(async () => {
  const s = await (await fetch('/state')).json();
  document.getElementById('state').textContent = JSON.stringify(s, null, 2);
}, 500);
document.getElementById('toggle').onclick = () => fetch('/toggle', {method: 'POST'});
