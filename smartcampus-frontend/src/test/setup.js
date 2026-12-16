// jsdom n'implémente pas scrollTo
window.scrollTo = () => {};
Element.prototype.scrollIntoView = () => {};
