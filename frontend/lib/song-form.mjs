const MAX_SONG_BYTES = 30 * 1024 * 1024;
const badLink = (link) => link.trim() !== "" && !/^https?:\/\//i.test(link.trim());

/** What stops this song being sent, in words for the form, or null. */
export function songProblem({ file, title, artist, url, image }) {
  if (!file) return "Choose an audio file.";
  if (file.size > MAX_SONG_BYTES) return "That file is over 30 MB. Choose a smaller one.";
  if (!title.trim()) return "Enter a title.";
  if (!artist.trim()) return "Enter an artist.";
  if (badLink(url)) return "The song link must start with http:// or https://.";
  if (badLink(image)) return "The cover image link must start with http:// or https://.";
  return null;
}
