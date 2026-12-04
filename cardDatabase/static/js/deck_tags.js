//  Deck tag picker: a button that opens a dialog of tag toggles, with the picked tags shown
//  as chips next to the button. A picker carrying data-max-tags stops at that many tags.
$(function () {
    $('.deck-tag-picker').each(function () {
        const picker = $(this);
        const dialog = picker.find('.deck-tag-dialog').get(0);
        const maxTags = parseInt(picker.data('max-tags'), 10) || 0;

        function refresh() {
            const checked = picker.find('.deck-tag-input:checked');
            if (maxTags) {
                picker.find('.deck-tag-input:not(:checked)').prop('disabled', checked.length >= maxTags);
                picker.find('.deck-tag-count').text(`${checked.length} of ${maxTags} tags selected`);
            } else {
                picker.find('.deck-tag-count').text(`${checked.length} selected`);
            }

            //  The chips beside the button are copies of the picked toggles; clicking one drops the tag
            const summary = picker.find('.deck-tag-summary').empty();
            checked.each(function () {
                const chip = $(this).siblings('.deck-tag').clone();
                chip.attr({'data-tag': this.value, 'role': 'button', 'tabindex': 0, 'title': 'Remove this tag'});
                chip.append(' <i class="fa-solid fa-xmark"></i>');
                summary.append(chip);
            });
        }

        function removeTag(chip) {
            picker.find('.deck-tag-input').filter(function () {
                return this.value === $(chip).data('tag');
            }).prop('checked', false);
            refresh();
        }

        picker.on('click', '.deck-tag-open', function () {
            dialog.showModal();
        });
        picker.on('click', '.deck-tag-close', function () {
            dialog.close();
        });
        picker.on('click', '.deck-tag-clear', function () {
            picker.find('.deck-tag-input').prop('checked', false);
            refresh();
        });
        picker.on('click', '.deck-tag-summary .deck-tag', function () {
            removeTag(this);
        });
        picker.on('keydown', '.deck-tag-summary .deck-tag', function (event) {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                removeTag(this);
            }
        });
        //  A click on the backdrop lands on the dialog element itself, not on anything inside it
        $(dialog).on('click', function (event) {
            if (event.target === dialog) {
                dialog.close();
            }
        });
        picker.on('change', '.deck-tag-input', refresh);
        refresh();
    });
});
