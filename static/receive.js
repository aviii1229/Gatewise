document.querySelector("#receive").onclick = async () => {
  const res = await fetch(location.pathname, {
    method: "POST",
    headers: { "X-Gatewise": "1" },
  });
  if (!res.ok) return alert("Report link expired or unavailable");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await res.blob());
  a.download = "gatewise-report.pdf";
  a.click();
};
