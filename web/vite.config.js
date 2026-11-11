export default {
    // "./" gjør at nettsiden fungerer både på localhost og på GitHub Pages
    base: "./",
    // Ferdig bygget nettside havner i ../docs, som GitHub Pages kan vise
    build: { outDir: "../docs", emptyOutDir: true, chunkSizeWarningLimit: 2500 },
  };