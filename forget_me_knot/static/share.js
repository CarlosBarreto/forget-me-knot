// The picture a guest posts: Instagram takes images, not links, so the note has to be drawn.
// 1080 x 1920 for a story; everything that matters also survives the 4:5 crop of a post.
async function noteCard(event, words) {
  const open = async src => { const img = new Image(); img.src = src; await img.decode(); return img; };
  const [cloth, cover] = await Promise.all([open(`/static/card.jpg${STAMP}`), open(coverOf(event.cover)), document.fonts.load('500 100px "Host Grotesk"')]);
  const canvas = document.createElement("canvas"), c = canvas.getContext("2d");
  canvas.width = 1080; canvas.height = 1920;
  c.drawImage(cloth, 0, 0, 1080, 1920);
  const font = size => { c.font = `500 ${size}px "Host Grotesk", Arial, sans-serif`; c.letterSpacing = `${-size * .035}px`; };
  const wrap = text => text.split(" ").reduce((lines, word) => {
    const line = lines.at(-1), longer = line ? `${line} ${word}` : word;
    if (c.measureText(longer).width <= 920) lines[lines.length - 1] = longer; else lines.push(word);
    return lines;
  }, [""]).filter(Boolean);
  let size = 156, lines;
  do { size -= 4; font(size); lines = wrap(event.title); } while (size > 44 && (lines.length * size > 165 || lines.some(l => c.measureText(l).width > 920)));
  c.fillStyle = "#fff"; c.textBaseline = "alphabetic"; c.shadowColor = "rgb(20 40 140 / .55)"; c.shadowBlur = 18;
  lines.forEach((line, i) => c.fillText(line, 78, 880 - (lines.length - 1 - i) * size));
  const top = 880 - (lines.length - .12) * size;
  font(56); c.fillText(words, 80, top - 34, 920);
  c.shadowColor = "rgb(12 22 80 / .7)"; c.shadowBlur = 60; c.shadowOffsetY = 34;
  c.drawImage(cover, 80, 930, 920, 690);
  c.shadowColor = "transparent"; font(46); c.fillText("Forget-Me-Knot", 80, 1712);
  const blob = await new Promise(done => canvas.toBlob(done, "image/jpeg", .9));
  return new File([blob], "forget-me-knot.jpg", { type: "image/jpeg" });
}
