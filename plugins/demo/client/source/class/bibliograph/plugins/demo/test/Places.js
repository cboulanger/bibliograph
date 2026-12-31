/** Unit tests of the place of the card */
@qx.define.Class()
class Places extends qx.dev.unit.TestCase {
  static CARD = { width: 330, height: 150 };
  static PAGE = { width: 1280, height: 800 };

  /**
   * @param {[number, number, number, number]} area left, top, width and height
   * @param {string} [last]
   * @returns {{left: number, top: number, side: string|null, notch: number}}
   */
  beside([left, top, width, height], last) {
    const { CARD, PAGE } = Places;
    return bibliograph.plugins.demo.Places.beside({ left, top, width, height }, CARD, PAGE, last);
  }

  "test the card is where there is space"() {
    this.assertEquals("right", this.beside([10, 100, 300, 30]).side);
    this.assertEquals("below", this.beside([330, 100, 900, 30]).side);
    this.assertEquals("left", this.beside([1200, 700, 60, 30]).side);
    this.assertEquals("above", this.beside([100, 760, 1100, 30]).side);
    this.assertNull(this.beside([0, 0, 1280, 800]).side);
  }

  "test the card stays on its side if it can"() {
    this.assertEquals("below", this.beside([10, 100, 300, 30], "below").side);
    this.assertEquals("right", this.beside([10, 760, 300, 30], "below").side);
  }

  "test the card covers neither the target nor the edge of the page"() {
    const { CARD, PAGE } = Places;
    for (const area of [[10, 100, 300, 30], [330, 5, 900, 30], [1200, 700, 60, 30], [100, 760, 1100, 30]]) {
      const { left, top, notch, side } = this.beside(area);
      this.assertTrue(left >= 8 && top >= 8 && left + CARD.width <= PAGE.width - 8 && top + CARD.height <= PAGE.height - 8);
      const [x, y, width, height] = area;
      this.assertTrue(left >= x + width || left + CARD.width <= x || top >= y + height || top + CARD.height <= y);
      this.assertInRange(notch, 16, (["left", "right"].includes(side) ? CARD.height : CARD.width) - 16);
    }
  }
}
