/**
 * Testy maszyny stanu pickera katalogu miejscowości (logika bez DOM).
 */
'use strict';

require('../locality-picker.js');

const createState = window.WikikracjaLocalityPicker.createState;

describe('locality picker state', () => {
	test('setItems opens the list and activates the first item', () => {
		const state = createState();
		state.setItems([{id: 1, name: 'Koluszki'}, {id: 2, name: 'Kołobrzeg'}]);
		expect(state.open).toBe(true);
		expect(state.activeIndex).toBe(0);
		expect(state.activeItem().name).toBe('Koluszki');
	});

	test('setItems with empty result opens with no active item', () => {
		const state = createState();
		state.setItems([]);
		expect(state.open).toBe(true);
		expect(state.activeIndex).toBe(-1);
		expect(state.activeItem()).toBeNull();
	});

	test('move wraps around in both directions', () => {
		const state = createState();
		state.setItems([{id: 1}, {id: 2}, {id: 3}]);
		state.move(1);
		expect(state.activeIndex).toBe(1);
		state.move(1);
		expect(state.activeIndex).toBe(2);
		state.move(1);
		expect(state.activeIndex).toBe(0);
		state.move(-1);
		expect(state.activeIndex).toBe(2);
	});

	test('move on a closed list reopens it at the edge', () => {
		const state = createState();
		state.setItems([{id: 1}, {id: 2}]);
		state.close();
		state.move(1);
		expect(state.open).toBe(true);
		expect(state.activeIndex).toBe(0);
		state.close();
		state.move(-1);
		expect(state.activeIndex).toBe(1);
	});

	test('move with no items is a no-op', () => {
		const state = createState();
		state.move(1);
		expect(state.activeIndex).toBe(-1);
		expect(state.open).toBe(false);
	});

	test('close resets the active item but keeps items', () => {
		const state = createState();
		state.setItems([{id: 1}]);
		state.close();
		expect(state.open).toBe(false);
		expect(state.activeIndex).toBe(-1);
		expect(state.items).toHaveLength(1);
	});

	test('clear empties items and closes', () => {
		const state = createState();
		state.setItems([{id: 1}]);
		state.clear();
		expect(state.items).toHaveLength(0);
		expect(state.open).toBe(false);
	});

	test('setItems copies the input array', () => {
		const state = createState();
		const source = [{id: 1}];
		state.setItems(source);
		source.push({id: 2});
		expect(state.items).toHaveLength(1);
	});
});
